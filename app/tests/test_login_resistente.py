"""Login ante ráfagas, fallas de limpieza y logins simultáneos (QRX-035)."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from sqlalchemy import create_engine, make_url, text

from app.config import settings
from app.services import auth
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    CLAVE,
    RAIZ,
    admin,
    app_real,
    cambiar,
    cliente,
    cliente_de,
    datos,
    entrar,
    motor_app,
    sesiones_de,
    uno,
)

# ruff: noqa: F811

INDICE = "ix_intentos_login_creado_en"


def test_verificaciones_simultaneas_respetan_el_tope(monkeypatch):
    class Medidor:
        """Cuenta cuántos cálculos coinciden, sin gastar memoria."""

        def __init__(self):
            self.candado, self.activos, self.maximo = Lock(), 0, 0

        def _calcular(self, *_):
            with self.candado:
                self.activos += 1
                self.maximo = max(self.maximo, self.activos)
            time.sleep(0.03)
            with self.candado:
                self.activos -= 1
            return True

        verify = hash = _calcular

    medidor, tope = Medidor(), settings.contrasenas_simultaneas
    monkeypatch.setattr(auth, "_ARGON2", medidor)
    with ThreadPoolExecutor(tope * 4) as grupo:
        verificar = [grupo.submit(auth.verificar_hash, "hash", CLAVE) for _ in range(tope * 2)]
        crear = [grupo.submit(auth.hash_contrasena, CLAVE) for _ in range(tope * 2)]
        assert all(t.result(10) for t in verificar + crear)  # las demás esperan, no fallan
    assert medidor.maximo == tope


def test_un_calculo_fallido_no_ocupa_el_turno_para_siempre():
    for _ in range(settings.contrasenas_simultaneas + 1):
        assert not auth.verificar_hash("esto no es un hash", CLAVE)
    with ThreadPoolExecutor(1) as hilo:
        assert hilo.submit(auth.hash_contrasena, CLAVE).result(10).startswith("$argon2id$")


def test_fallo_de_limpieza_no_impide_el_login(admin, cliente, datos, caplog):
    cambiar(admin, "REVOKE EXECUTE ON FUNCTION limpiar_intentos_login() FROM quirox_app")
    try:
        with caplog.at_level(logging.INFO, logger="quirox.acceso"):
            respuesta = entrar(cliente, datos["correo_medico"])
    finally:
        cambiar(admin, "GRANT EXECUTE ON FUNCTION limpiar_intentos_login() TO quirox_app")
    assert respuesta.status_code == 200
    assert cliente.get("/api/auth/yo").status_code == 200
    errores = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(errores) == 1
    assert "limpiar" in errores[0].getMessage()
    assert datos["correo_medico"] not in caplog.text


def test_limpieza_usa_el_indice_por_fecha(admin):
    with admin.connect() as c:
        cuerpo = c.scalar(
            text("SELECT prosrc FROM pg_proc WHERE proname = 'limpiar_intentos_login'")
        )
        # La tabla de prueba es pequeña y el planificador la leería completa.
        c.execute(text("SET LOCAL enable_seqscan = off"))
        plan = "\n".join(c.scalars(text(f"EXPLAIN {cuerpo}")))
    assert INDICE in plan


def test_logins_simultaneos_con_rehash_entran_los_dos(admin, app_real, datos, monkeypatch):
    viejo = PasswordHasher(time_cost=1, memory_cost=1024).hash(CLAVE)
    cambiar(
        admin, "UPDATE usuarios SET contrasena_hash = :h WHERE id = :u", h=viejo, u=datos["medico"]
    )
    # Los dos verifican el hash viejo antes de que alguno lo renueve.
    juntos, real = Barrier(2), auth.verificar_hash

    def verificar(guardado, contrasena):
        resultado = real(guardado, contrasena)
        if guardado == viejo:
            juntos.wait(10)
        return resultado

    monkeypatch.setattr(auth, "verificar_hash", verificar)
    clientes = [cliente_de(app_real), cliente_de(app_real)]
    with ThreadPoolExecutor(2) as grupo:
        codigos = list(grupo.map(lambda c: entrar(c, datos["correo_medico"]).status_code, clientes))
    assert codigos == [200, 200]
    assert sesiones_de(admin, datos["medico"]) == 2
    nuevo = uno(admin, "SELECT contrasena_hash FROM usuarios WHERE id = :u", u=datos["medico"])
    assert nuevo != viejo
    assert not PasswordHasher().check_needs_rehash(nuevo)


@pytest.fixture
def como_quirox_owner(admin, monkeypatch):
    """Base aparte, propiedad de `quirox_owner`, a la que Alembic entra con ese mismo rol."""
    base = "quirox_migra_como_owner_test"
    servidor = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    borrar = f"DROP DATABASE IF EXISTS {base} WITH (FORCE)"
    with servidor.connect() as c:
        c.execute(text(borrar))
        c.execute(text("GRANT quirox_auth TO quirox_owner WITH ADMIN OPTION"))
        c.execute(text(f"CREATE DATABASE {base} OWNER quirox_owner"))
    url = make_url(settings.database_url).set(database=base)
    propia = url.update_query_dict({"options": "-c role=quirox_owner"})
    monkeypatch.setattr(settings, "database_url", propia.render_as_string(hide_password=False))
    motor = create_engine(settings.database_url)
    yield motor
    motor.dispose()
    with servidor.connect() as c:
        c.execute(text(borrar))
        c.execute(text("REVOKE quirox_auth FROM quirox_owner"))
    servidor.dispose()


def test_migraciones_suben_y_bajan_como_quirox_owner(como_quirox_owner):
    def consulta(sql: str):
        with como_quirox_owner.connect() as c:
            return c.scalar(text(sql))

    assert consulta("SELECT current_user") == "quirox_owner"
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "migrations"))
    fallo = None
    try:
        command.upgrade(config, "head")
        # Bajar la limpieza no puede quitarle al dueño permisos sobre su propia tabla.
        command.downgrade(config, "0002")
        assert consulta("SELECT has_table_privilege('intentos_login', 'DELETE')")
        command.upgrade(config, "head")
        command.check(config)
        assert not consulta(
            "SELECT has_function_privilege('public', 'limpiar_intentos_login()', 'EXECUTE')"
        )
        command.downgrade(config, "base")
        command.upgrade(config, "head")
    except Exception as error:  # noqa: BLE001  (se reporta como fallo de la prueba)
        fallo = str(error).splitlines()[0]
    assert fallo is None

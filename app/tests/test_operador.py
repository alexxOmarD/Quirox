"""Comandos del operador (QRX-034): alta del primer médico y contraseñas olvidadas."""

import os
import runpy
import secrets
import subprocess
import sys
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text

from app import operador
from app.config import settings
from app.db import get_engine
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    CLAVE,
    HASH,
    RAIZ,
    admin,
    app_real,
    cliente_de,
    datos,
    entrar,
    motor_app,
    uno,
)

# ruff: noqa: F811

NUEVA = "clave-ficticia-del-operador"
DUENA = "quirox_prueba_duena"


@pytest.fixture
def teclear(monkeypatch):
    """Responde a la terminal; lo que falte por contestar hace fallar la prueba."""

    def _teclear(*respuestas: str, contrasenas: tuple[str, ...] = (NUEVA, NUEVA)) -> None:
        escritas, ocultas = iter(respuestas), iter(contrasenas)
        monkeypatch.setattr("builtins.input", lambda _="": next(escritas))
        monkeypatch.setattr(operador, "getpass", lambda _="": next(ocultas))

    return _teclear


@pytest.fixture
def cuentas(motor_app, monkeypatch):
    """`DATABASE_URL` es la dueña y `APP_DATABASE_URL` la de la aplicación, como en producción."""
    url = motor_app.url.render_as_string(hide_password=False)
    monkeypatch.setattr(settings, "app_database_url", url)
    get_engine.cache_clear()
    yield
    get_engine().dispose()
    get_engine.cache_clear()


def nuevos() -> tuple[str, str]:
    clave = uuid.uuid4().hex
    return f"consultorio-{clave}", f"medico-{clave}@ejemplo.test"


def alta(teclear, slug: str, correo: str, **extra) -> int:
    teclear("Consultorio Ficticio", slug, "Dra. Ficticia", correo, "", "", **extra)
    return operador.main(["alta"])


def cuantos(admin, slug: str, correo: str) -> tuple[int, int]:
    return (
        uno(admin, "SELECT count(*) FROM consultorios WHERE slug = :s", s=slug),
        uno(admin, "SELECT count(*) FROM usuarios WHERE correo = :c", c=correo),
    )


def test_alta_crea_consultorio_y_medico_que_puede_entrar(admin, app_real, cuentas, teclear, capsys):
    slug, correo = nuevos()
    assert alta(teclear, slug, correo.upper()) == 0
    assert NUEVA not in "".join(capsys.readouterr())

    respuesta = entrar(cliente_de(app_real), correo, NUEVA)
    assert respuesta.status_code == 200
    usuario = respuesta.json()["usuario"]
    assert (usuario["nombre"], usuario["rol"]) == ("Dra. Ficticia", "medico")
    consultorio = uno(admin, "SELECT id FROM consultorios WHERE slug = :s", s=slug)
    assert usuario["consultorio_id"] == str(consultorio)


def test_alta_con_correo_o_slug_repetido_no_cambia_nada(admin, datos, cuentas, teclear, capsys):
    slug, correo = nuevos()
    assert alta(teclear, slug, datos["correo_medico"]) == 1
    assert "correo" in capsys.readouterr().err
    assert cuantos(admin, slug, datos["correo_medico"]) == (0, 1)

    usado = uno(admin, "SELECT slug FROM consultorios WHERE id = :c", c=datos["consultorio"])
    assert alta(teclear, usado, correo) == 1
    assert "identificador" in capsys.readouterr().err
    assert cuantos(admin, usado, correo) == (1, 0)


@pytest.mark.parametrize(
    ("contrasenas", "motivo"),
    [
        (("corta-11chr", "corta-11chr"), "12 caracteres"),
        ((NUEVA, "no-es-la-misma-clave"), "no coinciden"),
        (("x" * 1025, "x" * 1025), "1024"),
    ],
)
def test_alta_rechaza_contrasena_corta(admin, cuentas, teclear, capsys, contrasenas, motivo):
    slug, correo = nuevos()
    assert alta(teclear, slug, correo, contrasenas=contrasenas) == 1
    assert motivo in capsys.readouterr().err
    assert cuantos(admin, slug, correo) == (0, 0)


@pytest.mark.parametrize(("slug", "correo"), [("Con Espacios", None), (None, "sin-arroba")])
def test_alta_rechaza_datos_con_los_que_nadie_podria_entrar(admin, cuentas, teclear, slug, correo):
    bueno, valido = nuevos()
    slug, correo = slug or bueno, correo or valido
    assert alta(teclear, slug, correo) == 1
    assert cuantos(admin, slug, correo) == (0, 0)


def test_la_contrasena_no_se_acepta_por_argumento(cuentas):
    for orden in (["alta", "--contrasena", NUEVA], ["contrasena", "alguien@ejemplo.test"]):
        with pytest.raises(SystemExit) as salida:
            operador.main(orden)
        assert salida.value.code == 2


@pytest.fixture
def base_de_duena(admin, monkeypatch):
    """Base aparte cuyo dueño migra y opera sin ser superusuario: RLS también le aplica."""
    clave, base = secrets.token_hex(16), "quirox_operador_test"
    servidor = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    borrar = (f"DROP DATABASE IF EXISTS {base} WITH (FORCE)", f"DROP ROLE IF EXISTS {DUENA}")
    with servidor.connect() as c:
        for orden in (
            *borrar,
            f"CREATE ROLE {DUENA} LOGIN CREATEROLE PASSWORD '{clave}'",
            f"GRANT quirox_auth, quirox_owner TO {DUENA} WITH ADMIN OPTION",
            f"CREATE DATABASE {base} OWNER {DUENA}",
        ):
            c.execute(text(orden))
    url = make_url(settings.database_url).set(username=DUENA, password=clave, database=base)
    monkeypatch.setattr(settings, "database_url", url.render_as_string(hide_password=False))
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "migrations"))
    command.upgrade(config, "head")
    motor = create_engine(servidor.url.set(database=base))
    yield motor
    motor.dispose()
    with servidor.connect() as c:
        for orden in borrar:
            c.execute(text(orden))
    servidor.dispose()


def test_alta_funciona_con_dueno_sin_superusuario(base_de_duena, teclear):
    with create_engine(settings.database_url).connect() as c:
        assert c.scalar(text("SELECT current_user")) == DUENA
        assert not c.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user"))
    slug, correo = nuevos()
    assert alta(teclear, slug, correo) == 0
    assert cuantos(base_de_duena, slug, correo) == (1, 1)


def test_restablecer_contrasena_cierra_todas_las_sesiones(
    app_real, datos, cuentas, teclear, capsys
):
    correo = datos["correo_medico"]
    celular, computadora, colega = (cliente_de(app_real) for _ in range(3))
    for cliente in (celular, computadora):
        assert entrar(cliente, correo).status_code == 200
    assert entrar(colega, datos["correo_asistente"]).status_code == 200

    teclear(f"  {correo.upper()} ")
    assert operador.main(["contrasena"]) == 0
    assert NUEVA not in "".join(capsys.readouterr())

    for cliente in (celular, computadora):
        assert cliente.get("/api/auth/yo").status_code == 401
    assert colega.get("/api/auth/yo").status_code == 200  # la de otra persona sigue
    assert entrar(cliente_de(app_real), correo, CLAVE).status_code == 401
    assert entrar(cliente_de(app_real), correo, NUEVA).status_code == 200


def test_restablecer_de_un_correo_inexistente_no_cambia_nada(
    admin, datos, cuentas, teclear, capsys
):
    teclear("nadie@ejemplo.test")
    assert operador.main(["contrasena"]) == 1
    assert "no existe" in capsys.readouterr().err

    teclear(datos["correo_medico"], contrasenas=("corta-11chr", "corta-11chr"))
    assert operador.main(["contrasena"]) == 1
    guardado = uno(admin, "SELECT contrasena_hash FROM usuarios WHERE id = :u", u=datos["medico"])
    assert guardado == HASH


def test_restablecer_avisa_si_la_cuenta_desaparece_mientras_escribe(
    admin, datos, cuentas, teclear, monkeypatch, capsys
):
    def borrar_y_responder(_=""):
        with admin.begin() as c:
            c.execute(text("DELETE FROM usuarios WHERE id = :u"), {"u": datos["medico"]})
        return NUEVA

    teclear(datos["correo_medico"])
    monkeypatch.setattr(operador, "getpass", borrar_y_responder)
    assert operador.main(["contrasena"]) == 1
    salida = capsys.readouterr()
    assert "Listo" not in salida.out
    assert "ya no existe" in salida.err


def test_restablecer_deja_rastro_solo_con_ids(motor_app, datos):
    """En un proceso aparte: dentro de pytest el registro ya viene configurado."""
    guion = (
        "import os, sys; from app import operador;"
        "operador.getpass = lambda _: os.environ['CLAVE_PRUEBA'];"
        "sys.exit(operador.main(['contrasena']))"
    )
    proceso = subprocess.run(
        [sys.executable, "-c", guion],
        input=datos["correo_medico"] + "\n",
        env=os.environ
        | {
            "CLAVE_PRUEBA": NUEVA,
            "APP_DATABASE_URL": motor_app.url.render_as_string(hide_password=False),
        },
        cwd=RAIZ,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proceso.returncode == 0
    assert f"contrasena_restablecida usuario_id={datos['medico']}" in proceso.stderr
    assert NUEVA not in proceso.stdout + proceso.stderr
    assert datos["correo_medico"] not in proceso.stderr


def test_restablecer_exige_la_cuenta_de_la_aplicacion(admin, datos, teclear, monkeypatch, capsys):
    monkeypatch.setattr(settings, "app_database_url", None)
    get_engine.cache_clear()
    teclear(datos["correo_medico"])
    try:
        assert operador.main(["contrasena"]) == 1
    finally:
        get_engine.cache_clear()
    assert "APP_DATABASE_URL" in capsys.readouterr().err
    guardado = uno(admin, "SELECT contrasena_hash FROM usuarios WHERE id = :u", u=datos["medico"])
    assert guardado == HASH


def test_semilla_usa_la_cuenta_duena(admin, cuentas, monkeypatch, capsys):
    # La cuenta de la aplicación no puede crear consultorios: si la usara, fallaría.
    usadas = []
    from app.fixtures import semilla

    real = semilla.cargar

    def anotar(motor):
        usadas.append(motor.url.username)
        return real(motor)

    semilla.cargar = anotar
    base = make_url(settings.database_url).database
    monkeypatch.setattr("sys.argv", ["app.fixtures", "--base", base])
    try:
        with pytest.raises(SystemExit) as salida:
            runpy.run_module("app.fixtures", run_name="__main__")
    finally:
        semilla.cargar = real
    assert salida.value.code == 0
    assert usadas == [make_url(settings.database_url).username]
    assert "consultorio:" in capsys.readouterr().out

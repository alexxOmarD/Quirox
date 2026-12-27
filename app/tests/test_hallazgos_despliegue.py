"""Hallazgos de seguridad que se cierran antes de desplegar (QRX-037)."""

import io
import logging
import os
import runpy
import subprocess
import sys
import time

import pytest
from pydantic import ValidationError
from sqlalchemy import make_url, text

from app import operador
from app.config import Settings, settings
from app.db import SesionApp
from app.fixtures import semilla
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
    uno,
)
from app.tests.test_operador import NUEVA, alta, cuantos, cuentas, nuevos, teclear  # noqa: F401

# ruff: noqa: F811

SECRETO = "clave-ficticia-por-argumento"


# --- Datos semilla ------------------------------------------------------------------------------


@pytest.fixture
def sembrar(admin, monkeypatch, capsys):
    """Corre el comando y devuelve (código, texto mostrado, veces que se intentó escribir)."""

    def _sembrar(*argumentos: str, escribe: str | None = None):
        escrituras = []
        monkeypatch.setattr(semilla, "cargar", lambda motor: escrituras.append(motor) or {})
        monkeypatch.setattr(sys, "argv", ["app.fixtures", *argumentos])
        entrada = io.StringIO("" if escribe is None else escribe + "\n")
        entrada.isatty = lambda: escribe is not None
        monkeypatch.setattr(sys, "stdin", entrada)
        codigo = 0
        try:
            runpy.run_module("app.fixtures", run_name="__main__")
        except SystemExit as salida:
            codigo = salida.code
        return codigo, "".join(capsys.readouterr()), len(escrituras)

    return _sembrar


def test_semilla_no_escribe_sin_confirmar_la_base(sembrar):
    base = make_url(settings.database_url).database
    codigo, salida, escrituras = sembrar()  # sin terminal y sin --base
    assert (codigo, escrituras) == (1, 0)
    assert "--base" in salida

    for intento in ({"escribe": "otra"}, {"escribe": ""}, {"escribe": "s"}):
        codigo, salida, escrituras = sembrar(**intento)
        assert (codigo, escrituras) == (1, 0)
        assert base in salida  # muestra dónde iba a escribir
    assert sembrar("--base", "otra")[::2] == (1, 0)


def test_semilla_escribe_con_la_base_confirmada(sembrar):
    base = make_url(settings.database_url).database
    assert sembrar("--base", base)[::2] == (0, 1)
    assert sembrar(escribe=base)[::2] == (0, 1)


# --- Login --------------------------------------------------------------------------------------


def test_login_no_espera_a_una_limpieza_bloqueada(admin, cliente, datos, caplog):
    cambiar(
        admin,
        "INSERT INTO intentos_login (correo_hash, ip, creado_en)"
        " VALUES ('bloqueada', '192.0.2.1', now() - interval '8 days')",
    )
    try:
        with admin.connect() as otra:
            otra.execute(text("SET LOCAL idle_in_transaction_session_timeout = '4s'"))
            otra.execute(
                text("SELECT 1 FROM intentos_login WHERE correo_hash = 'bloqueada' FOR UPDATE")
            )
            inicio = time.monotonic()
            with caplog.at_level(logging.ERROR, logger="quirox.acceso"):
                respuesta = entrar(cliente, datos["correo_medico"])
            tardanza = time.monotonic() - inicio
            otra.invalidate()  # si el plazo ya la cerró, no hay nada que deshacer
        assert respuesta.status_code == 200
        assert tardanza < 1
        assert "limpiar" in caplog.text
        assert cliente.get("/api/auth/yo").status_code == 200
    finally:
        cambiar(admin, "DELETE FROM intentos_login WHERE correo_hash = 'bloqueada'")


# --- Comandos del operador ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "orden",
    [
        [SECRETO],
        ["contrasena", SECRETO],
        ["alta", "--contrasena", SECRETO],
        ["alta", f"--contrasena={SECRETO}"],
        ["alta", f"-h{SECRETO}"],
        ["alta", f"--help={SECRETO}"],
    ],
)
def test_contrasena_por_argumento_no_se_repite_en_el_error(orden, capsys):
    with pytest.raises(SystemExit):
        operador.main(orden)
    assert SECRETO not in "".join(capsys.readouterr())


@pytest.fixture
def interrumpir_al_guardar(monkeypatch):
    """Ctrl+C llega cuando la base ya confirmó, pero el comando todavía no lo sabe."""
    real = SesionApp.commit

    def commit(db):
        real(db)
        raise KeyboardInterrupt

    monkeypatch.setattr(SesionApp, "commit", commit)


def test_interrumpir_al_guardar_no_afirma_que_nada_cambio(
    admin, datos, cuentas, teclear, capsys, interrumpir_al_guardar
):
    slug, correo = nuevos()
    assert alta(teclear, slug, correo) == 130
    salida = capsys.readouterr().err
    assert "no se cambió nada" not in salida.lower()
    assert "comprueba" in salida.lower()
    assert cuantos(admin, slug, correo) == (1, 1)

    teclear(datos["correo_medico"])
    assert operador.main(["contrasena"]) == 130
    assert "no se cambió nada" not in capsys.readouterr().err.lower()


@pytest.mark.parametrize("motivo", [KeyboardInterrupt, EOFError])
def test_cancelar_mientras_pregunta_si_afirma_que_nada_cambio(
    datos, cuentas, teclear, monkeypatch, capsys, motivo
):
    def cancelar(_=""):
        raise motivo

    teclear(datos["correo_medico"])
    monkeypatch.setattr(operador, "getpass", cancelar)
    assert operador.main(["contrasena"]) == 130
    assert "no se cambió nada" in capsys.readouterr().err.lower()


def test_nombre_de_la_cuenta_sin_caracteres_de_control(admin, datos, cuentas, teclear, capsys):
    nombre = "Dra.\x1b[2K\r\u202eOtra"
    cambiar(admin, "UPDATE usuarios SET nombre = :n WHERE id = :u", n=nombre, u=datos["medico"])
    teclear(datos["correo_medico"])
    assert operador.main(["contrasena"]) == 0
    salida = capsys.readouterr().out
    assert "Dra." in salida
    assert not {"\x1b", "\r", "\u202e"} & set(salida)


# --- Configuración ------------------------------------------------------------------------------


@pytest.mark.parametrize("variable", ["DATABASE_URL", "APP_DATABASE_URL"])
@pytest.mark.parametrize(
    "url",
    [
        "postgresql://quirox:zorro@gato:perro@localhost:5432/quirox",  # @ y : sin codificar
        "postgresql://quirox:zorro@gato@localhost/quirox",
        "postgresql://quirox:zorro@gato/perro@localhost/quirox",
        "postgresql://quirox:zorro/quirox",  # falta el servidor
        "quirox:zorro@localhost/quirox",  # falta el esquema
    ],
)
def test_url_mal_escrita_no_muestra_la_contrasena(variable, url):
    validas = {"DATABASE_URL": settings.database_url, "APP_DATABASE_URL": settings.database_url}
    proceso = subprocess.run(
        [sys.executable, "-m", "app.operador", "contrasena" if "APP" in variable else "alta"],
        input="Uno\nuno\nDos\ndos@ejemplo.test\n\n\n",
        env=os.environ | validas | {variable: url},
        cwd=RAIZ,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    salida = proceso.stdout + proceso.stderr
    assert not [parte for parte in ("zorro", "gato", "perro") if parte in salida]
    assert proceso.returncode != 0
    assert variable.lower() in salida  # dice cuál corregir


def test_las_url_validas_se_aceptan():
    for url in (
        "postgresql://quirox:cla%40ve@localhost:5432/quirox",
        "postgresql:///quirox_test",
        "postgres://u:c@servidor.ejemplo.test/base?sslmode=require",
    ):
        assert Settings(database_url=url).database_url.startswith("postgresql+psycopg://")


def test_contrasenas_simultaneas_tiene_maximo():
    assert Settings(contrasenas_simultaneas=16).contrasenas_simultaneas == 16
    with pytest.raises(ValidationError):
        Settings(contrasenas_simultaneas=17)

"""Configuración con la que arranca en producción: `Dockerfile` y `render.yaml` (QRX-036)."""

import json
import os
import re
import signal
import socket
import subprocess
import time

import httpx
import pytest

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    CLAVE,
    ORIGEN,
    RAIZ,
    admin,
    cambiar,
    motor_app,
)

# ruff: noqa: F811

TECHO = 3


def comando_del_dockerfile() -> list[str]:
    cmd = re.search(r"^CMD (\[.+\])$", (RAIZ / "Dockerfile").read_text(), re.MULTILINE)
    # Lo único que cambia: la prueba no se abre a la red.
    return [parte.replace("0.0.0.0", "127.0.0.1") for parte in json.loads(cmd[1])]


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def servidor(admin, motor_app, tmp_path):
    # Todas las peticiones llegan de 127.0.0.1: se olvidan los intentos de corridas anteriores.
    cambiar(admin, "DELETE FROM intentos_login WHERE ip = '127.0.0.1'")
    puerto = puerto_libre()
    entorno = os.environ | {
        "PORT": str(puerto),
        "APP_DATABASE_URL": motor_app.url.render_as_string(hide_password=False),
        "ORIGEN_APP": ORIGEN,
        "SALTOS_PROXY": "0",
        "LOGIN_TECHO_IP": str(TECHO),
    }
    entorno.pop("FORWARDED_ALLOW_IPS", None)
    with (tmp_path / "servidor.log").open("w+") as log:
        proceso = subprocess.Popen(
            comando_del_dockerfile(), cwd=RAIZ, env=entorno, stdout=log, stderr=log,
            start_new_session=True,
        )  # fmt: skip
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{puerto}", timeout=10) as cliente:
                for _ in range(100):
                    try:
                        cliente.get("/api/health")
                        break
                    except httpx.TransportError:
                        time.sleep(0.1)
                else:
                    log.seek(0)
                    pytest.fail(f"el servidor no arrancó: {log.read()[-1000:]}")
                yield cliente
        finally:
            os.killpg(proceso.pid, signal.SIGTERM)
            proceso.wait(10)


def test_el_servidor_ignora_cabeceras_de_proxy_inventadas(servidor):
    codigos = [
        servidor.post(
            "/api/auth/login",
            json={"correo": f"nadie-{i}@ejemplo.test", "contrasena": CLAVE},
            headers={"Origin": ORIGEN, "X-Forwarded-For": f"203.0.113.{i}"},
        ).status_code
        for i in range(TECHO + 2)
    ]
    # Cambiar de IP en la cabecera no da intentos nuevos.
    assert codigos == [401] * TECHO + [429] * 2


@pytest.mark.parametrize(
    "variable", ["DATABASE_URL", "APP_DATABASE_URL", "ORIGEN_APP", "SALTOS_PROXY"]
)
def test_render_pide_las_variables_de_acceso(variable):
    render = (RAIZ / "render.yaml").read_text()
    # `sync: false`: el valor se escribe en Render y nunca en el repositorio.
    assert re.search(rf"^\s+- key: {variable}\n\s+sync: false\b", render, re.MULTILINE)

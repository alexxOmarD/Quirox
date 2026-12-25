import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.db import get_engine
from app.main import app
from app.tests.test_auth import admin, motor_app  # noqa: F401  (fixtures compartidas)


@pytest.fixture(autouse=True)
def conectada_como_la_aplicacion(motor_app):  # noqa: F811
    app.dependency_overrides[get_engine] = lambda: motor_app
    yield
    app.dependency_overrides.clear()


def test_health_responde_ok() -> None:
    response = TestClient(app).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_responde_503_sin_base_de_datos() -> None:
    # El puerto 1 no tiene servidor: la conexión falla siempre y rápido.
    sin_base = create_engine(
        "postgresql+psycopg://nadie@127.0.0.1:1/nada",
        connect_args={"connect_timeout": 1},
    )
    app.dependency_overrides[get_engine] = lambda: sin_base
    try:
        response = TestClient(app).get("/api/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503


def test_ready_responde_200_con_base_de_datos() -> None:
    response = TestClient(app).get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ruta_api_desconocida_responde_404() -> None:
    assert TestClient(app).get("/api/no-existe").status_code == 404


def test_respuestas_con_cabeceras_de_seguridad_y_api_sin_cache() -> None:
    headers = TestClient(app).get("/api/health").headers

    assert "default-src 'self'" in headers["content-security-policy"]
    assert "max-age=" in headers["strict-transport-security"]
    assert headers["cache-control"] == "no-store"


def test_documentacion_de_la_api_apagada_por_omision() -> None:
    assert app.openapi_url is None
    assert app.docs_url is None

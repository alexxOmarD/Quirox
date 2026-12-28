"""La agenda pide las cirugías de un médico, a cualquier hora y día de la semana (QRX-038)."""

import uuid

import pytest

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    HASH,
    admin,
    app_real,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    insertar,
    motor_app,
)

# ruff: noqa: F811

# Semana del lunes 1 al domingo 7 de marzo de 2027, hora de México.
SEMANA = {"desde": "2027-03-01T00:00:00-06:00", "hasta": "2027-03-08T00:00:00-06:00"}


@pytest.fixture
def asistente(app_real, datos):
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_asistente"]).status_code == 200
    return cliente


@pytest.fixture
def colega(admin, datos) -> uuid.UUID:
    with admin.begin() as c:
        return insertar(
            c, "usuarios", consultorio_id=datos["consultorio"], nombre="Dr. Colega", rol="medico",
            correo=f"colega-{uuid.uuid4().hex}@ejemplo.test", contrasena_hash=HASH,
        )  # fmt: skip


def registrar(cliente, datos, medico, procedimiento, fecha="2027-03-03T10:00:00-06:00"):
    respuesta = cliente.post(
        "/api/cirugias",
        json={
            "paciente_id": str(datos["paciente"]), "procedimiento": procedimiento, "fecha": fecha,
            "equipo": [], "origen": "urgencia", "medico_id": str(medico),
        },
    )  # fmt: skip
    assert respuesta.status_code == 201


def de_la_semana(cliente, **filtros) -> list[str]:
    respuesta = cliente.get("/api/cirugias", params=SEMANA | filtros)
    assert respuesta.status_code == 200
    return [c["procedimiento"] for c in respuesta.json()]


def test_cirugias_se_filtran_por_medico(datos, asistente, colega):
    registrar(asistente, datos, datos["medico"], "Propia")
    registrar(asistente, datos, colega, "Del colega")
    assert de_la_semana(asistente, medico_id=str(datos["medico"])) == ["Propia"]
    assert de_la_semana(asistente, medico_id=str(colega)) == ["Del colega"]
    assert len(de_la_semana(asistente)) == 2


def test_medico_de_otro_consultorio_no_devuelve_cirugias(admin, app_real, datos, asistente):
    ajeno = crear_consultorio(admin)
    registrar(asistente, datos, datos["medico"], "Propia")
    assert de_la_semana(asistente, medico_id=str(ajeno["medico"])) == []
    otro = cliente_de(app_real)
    assert entrar(otro, ajeno["correo_asistente"]).status_code == 200
    assert de_la_semana(otro, medico_id=str(datos["medico"])) == []


def test_madrugada_y_domingo_salen_en_su_semana(datos, asistente):
    medico = datos["medico"]
    registrar(asistente, datos, medico, "Domingo de noche", "2027-03-07T23:30:00-06:00")
    registrar(asistente, datos, medico, "Lunes de madrugada", "2027-03-01T00:30:00-06:00")
    registrar(asistente, datos, medico, "Lunes siguiente", "2027-03-08T00:00:00-06:00")
    esperadas = ["Lunes de madrugada", "Domingo de noche"]
    assert de_la_semana(asistente, medico_id=str(medico)) == esperadas

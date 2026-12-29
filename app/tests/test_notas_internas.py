"""Notas internas y @menciones entre doctor y asistente (QRX-031, IDEA.md §6 NotaInterna)."""

import pytest
from sqlalchemy import text

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    motor_app,
)

# ruff: noqa: F811


def _entrar(app_real, datos, rol):
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos[f"correo_{rol}"]).status_code == 200
    return cliente


@pytest.fixture
def medico(app_real, datos):
    return _entrar(app_real, datos, "medico")


@pytest.fixture
def asistente(app_real, datos):
    return _entrar(app_real, datos, "asistente")


def eventos(admin, consultorio_id) -> list[tuple[str, dict]]:
    with admin.connect() as c:
        filas = c.execute(
            text("SELECT tipo, datos FROM eventos WHERE consultorio_id = :c"),
            {"c": consultorio_id},
        )
        return [(f.tipo, f.datos) for f in filas]


def nota(cliente, **cambios):
    cuerpo = {"texto": "Confirmar el seguro antes de la cirugía"} | cambios
    return cliente.post("/api/notas-internas", json=cuerpo)


def test_mencion_crea_pendiente_para_el_mencionado(admin, datos, asistente, medico):
    respuesta = nota(
        asistente,
        menciones=[str(datos["medico"])],
        recurso_tipo="paciente",
        recurso_id=str(datos["paciente"]),
    )
    assert respuesta.status_code == 201, respuesta.text

    mencion = [p for p in medico.get("/api/pendientes").json() if p["origen"] == "mencion"]
    assert len(mencion) == 1, mencion
    assert mencion[0]["asignado_a"] == str(datos["medico"])
    assert mencion[0]["paciente_id"] == str(datos["paciente"])
    # El texto de la nota no se copia al pendiente: es dato de salud.
    assert "seguro" not in mencion[0]["texto"]

    creados = [d for t, d in eventos(admin, datos["consultorio"]) if t == "pendiente.creado"]
    assert creados == [{"pendiente_id": mencion[0]["id"]}]


def test_nota_queda_ligada_a_su_registro(datos, asistente):
    respuesta = nota(asistente, recurso_tipo="paciente", recurso_id=str(datos["paciente"]))
    assert respuesta.status_code == 201, respuesta.text
    creada = respuesta.json()

    lista = asistente.get(
        "/api/notas-internas",
        params={"recurso_tipo": "paciente", "recurso_id": str(datos["paciente"])},
    ).json()
    assert [n["id"] for n in lista] == [creada["id"]]
    assert lista[0]["recurso_tipo"] == "paciente"
    assert lista[0]["recurso_id"] == str(datos["paciente"])
    assert lista[0]["autor_id"] == str(datos["asistente"])


def test_mencion_u_nota_de_otro_consultorio_da_404(admin, datos, asistente):
    ajeno = crear_consultorio(admin)

    mencion = nota(asistente, menciones=[str(ajeno["medico"])])
    assert mencion.status_code == 404, mencion.text
    ligada = nota(asistente, recurso_tipo="paciente", recurso_id=str(ajeno["paciente"]))
    assert ligada.status_code == 404, ligada.text

    with admin.connect() as c:
        para_ajeno = c.execute(
            text("SELECT count(*) FROM pendientes WHERE asignado_a = :u"),
            {"u": ajeno["medico"]},
        ).scalar_one()
    assert para_ajeno == 0
    assert [t for t, _ in eventos(admin, ajeno["consultorio"])] == []

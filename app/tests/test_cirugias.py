"""Cirugías y urgencias desde el celular, y los pendientes de la asistente (QRX-018)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cambiar,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    insertar,
    motor_app,
    uno,
)

# ruff: noqa: F811

FECHA = datetime(2027, 3, 4, 15, tzinfo=UTC)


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


def registrar(cliente, datos, **cambios):
    cuerpo = {
        "paciente_id": str(datos["paciente"]),
        "procedimiento": "Colecistectomía",
        "hospital": "Hospital Ficticio",
        "fecha": FECHA.isoformat(),
        "equipo": ["Dra. Anestesia Ficticia"],
        "origen": "programada",
    }
    return cliente.post("/api/cirugias", json=cuerpo | cambios)


def textos(cliente) -> list[str]:
    respuesta = cliente.get("/api/pendientes")
    assert respuesta.status_code == 200
    return sorted(p["texto"] for p in respuesta.json())


def eventos(admin, datos) -> list[tuple[str, dict]]:
    with admin.connect() as c:
        filas = c.execute(
            text("SELECT tipo, datos FROM eventos WHERE consultorio_id = :c"),
            {"c": datos["consultorio"]},
        )
        return [(f.tipo, f.datos) for f in filas]


def cirugias_de(admin, datos) -> int:
    return uno(admin, "SELECT count(*) FROM casos WHERE consultorio_id=:c", c=datos["consultorio"])


def test_registrar_cirugia_crea_pendientes_de_la_asistente(datos, medico, asistente):
    respuesta = registrar(medico, datos)
    assert respuesta.status_code == 201
    caso = respuesta.json()
    assert (caso["procedimiento"], caso["estado"]) == ("Colecistectomía", "programado")
    assert caso["medico_id"] == str(datos["medico"])
    assert caso["paciente_nombre"] == "Paciente Ficticia"

    pendientes = asistente.get("/api/pendientes").json()
    assert sorted(p["texto"] for p in pendientes) == [
        "Preparar el informe médico",
        "Registrar los honorarios",
    ]
    for p in pendientes:
        assert p["asignado_a"] == str(datos["asistente"])
        assert (p["caso_id"], p["paciente_id"]) == (caso["id"], str(datos["paciente"]))
        assert (p["paciente_nombre"], p["procedimiento"]) == (
            "Paciente Ficticia",
            "Colecistectomía",
        )


def test_cirugia_con_aseguradora_pide_sus_documentos(datos, medico, asistente):
    assert registrar(medico, datos, aseguradora="  AXA ").status_code == 201
    assert "Pedir los documentos de AXA" in textos(asistente)
    assert len(textos(asistente)) == 3


def test_publica_evento_cirugia_registrada(admin, datos, medico):
    caso = registrar(medico, datos, aseguradora="AXA").json()
    publicados = eventos(admin, datos)
    ids = {"caso_id": caso["id"], "paciente_id": str(datos["paciente"])}
    assert [d for t, d in publicados if t == "cirugia.registrada"] == [ids]
    creados = [d for t, d in publicados if t == "pendiente.creado"]
    assert len(creados) == 3 and all(d.keys() == {"pendiente_id"} for d in creados)
    accion = "SELECT accion FROM bitacora WHERE recurso_id = :i"
    assert uno(admin, accion, i=uuid.UUID(caso["id"])) == "cirugia.registrada"


def test_pendiente_se_marca_como_hecho(datos, medico, asistente):
    registrar(medico, datos)
    pendiente = asistente.get("/api/pendientes").json()[0]
    hecho = asistente.post(f"/api/pendientes/{pendiente['id']}/hecho")
    assert (hecho.status_code, hecho.json()["estado"]) == (200, "hecho")
    assert pendiente["texto"] not in textos(asistente)
    # Repetirlo no falla: dos pestañas pueden marcarlo a la vez.
    assert asistente.post(f"/api/pendientes/{pendiente['id']}/hecho").status_code == 200


def test_un_pendiente_cancelado_no_se_marca_como_hecho(admin, datos, medico, asistente):
    registrar(medico, datos)
    pendiente = asistente.get("/api/pendientes").json()[0]["id"]
    cambiar(admin, "UPDATE pendientes SET estado = 'cancelado' WHERE id = :i", i=pendiente)
    assert asistente.post(f"/api/pendientes/{pendiente}/hecho").status_code == 409


def test_las_cirugias_se_listan_por_rango_para_el_calendario(datos, medico, asistente):
    tarde = registrar(medico, datos, fecha=(FECHA + timedelta(days=1)).isoformat()).json()
    antes = registrar(medico, datos).json()
    registrar(medico, datos, fecha=(FECHA + timedelta(days=7)).isoformat())
    semana = {"desde": FECHA.isoformat(), "hasta": (FECHA + timedelta(days=7)).isoformat()}
    vistas = asistente.get("/api/cirugias", params=semana).json()
    assert [c["id"] for c in vistas] == [antes["id"], tarde["id"]]
    assert vistas[0]["paciente_nombre"] == "Paciente Ficticia"

    largo = {"desde": FECHA.isoformat(), "hasta": (FECHA + timedelta(days=90)).isoformat()}
    assert asistente.get("/api/cirugias", params=largo).status_code == 422


def test_el_doble_toque_no_registra_dos_cirugias(admin, app_real, datos, medico):
    otro = _entrar(app_real, datos, "medico")
    with ThreadPoolExecutor(2) as grupo:
        codigos = sorted(
            grupo.map(lambda c: registrar(c, datos).status_code, [medico, otro]),
        )
    assert codigos == [201, 409]
    assert cirugias_de(admin, datos) == 1
    # Otra cirugía del mismo paciente sí se registra.
    assert registrar(medico, datos, procedimiento="Apendicectomía").status_code == 201


def test_la_asistente_registra_a_nombre_del_medico(admin, datos, asistente):
    assert registrar(asistente, datos).json()["medico_id"] == str(datos["medico"])
    # Con dos médicos tiene que decir cuál: el sistema no lo adivina.
    with admin.begin() as c:
        segundo = insertar(
            c, "usuarios", consultorio_id=datos["consultorio"], nombre="Dr. Dos", rol="medico",
            correo=f"{uuid.uuid4().hex}@ejemplo.test", contrasena_hash="!",
        )  # fmt: skip
    assert registrar(asistente, datos, procedimiento="Hernia").status_code == 422
    elegido = registrar(asistente, datos, procedimiento="Hernia", medico_id=str(segundo))
    assert elegido.json()["medico_id"] == str(segundo)
    ajeno = registrar(asistente, datos, procedimiento="Otra", medico_id=str(datos["asistente"]))
    assert ajeno.status_code == 404


def test_un_medico_no_registra_a_nombre_de_otro(admin, datos, medico):
    with admin.begin() as c:
        segundo = insertar(
            c, "usuarios", consultorio_id=datos["consultorio"], nombre="Dr. Dos", rol="medico",
            correo=f"{uuid.uuid4().hex}@ejemplo.test", contrasena_hash="!",
        )  # fmt: skip
    assert registrar(medico, datos, medico_id=str(segundo)).status_code == 403


def test_sin_una_asistente_unica_los_pendientes_quedan_sin_asignar(admin, datos, medico):
    cambiar(admin, "UPDATE usuarios SET activo = false WHERE id = :u", u=datos["asistente"])
    registrar(medico, datos)
    assert {p["asignado_a"] for p in medico.get("/api/pendientes").json()} == {None}


def test_otro_consultorio_no_ve_ni_toca_nada(admin, app_real, datos, medico):
    registrar(medico, datos)
    pendiente = medico.get("/api/pendientes").json()[0]["id"]
    ajeno = crear_consultorio(admin)
    otra = _entrar(app_real, ajeno, "asistente")
    rango = {"desde": FECHA.isoformat(), "hasta": (FECHA + timedelta(days=1)).isoformat()}
    assert otra.get("/api/cirugias", params=rango).json() == []
    assert otra.get("/api/pendientes").json() == []
    assert otra.post(f"/api/pendientes/{pendiente}/hecho").status_code == 404
    assert registrar(otra, datos).status_code == 404  # paciente de otro consultorio
    assert cirugias_de(admin, ajeno) == 0


@pytest.mark.parametrize(
    "cambios",
    [
        {"procedimiento": "  "},
        {"procedimiento": "x" * 201},
        {"fecha": "2027-03-04T15:00:00"},  # sin zona horaria
        {"fecha": "1890-01-01T00:00:00Z"},
        {"origen": "otra"},
        {"aseguradora": "x" * 81},
        {"equipo": ["x"] * 21},
        {"consultorio_id": str(uuid.uuid4())},
    ],
)
def test_datos_invalidos_no_registran_nada(admin, datos, medico, cambios):
    assert registrar(medico, datos, **cambios).status_code == 422
    assert cirugias_de(admin, datos) == 0


def test_todo_pide_sesion(app_real):
    cliente = cliente_de(app_real)
    assert cliente.get("/api/pendientes").status_code == 401
    assert cliente.get("/api/cirugias").status_code == 401

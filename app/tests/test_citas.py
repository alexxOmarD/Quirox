"""Agenda sin empalmes (IDEA.md §4 paso 2 y §5; spec 002 P2c)."""

import json
import uuid
from datetime import UTC, datetime, timedelta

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
    uno,
)

# ruff: noqa: F811

BASE = datetime(2027, 3, 1, 9, 0, tzinfo=UTC)


def hora(minutos: int) -> str:
    return (BASE + timedelta(minutes=minutos)).isoformat()


@pytest.fixture
def agenda(admin, datos):
    """Consultorio con una sede, una solicitud nueva y un segundo médico."""
    with admin.begin() as c:
        datos["sede"] = insertar(c, "sedes", consultorio_id=datos["consultorio"], nombre="Sede Uno")
        datos["solicitud"] = insertar(
            c, "solicitudes", consultorio_id=datos["consultorio"], folio="SOL-000001",
            nombre="Carla Solicitante Ficticia", telefono="55 2222 1111",
            motivo="Dolor abdominal", tipo="cita",
        )  # fmt: skip
        datos["medico2"] = insertar(
            c, "usuarios", consultorio_id=datos["consultorio"],
            correo=f"medico2-{uuid.uuid4().hex}@ejemplo.test", nombre="Medica Dos Ficticia",
            contrasena_hash=HASH, rol="medico",
        )  # fmt: skip
    return datos


def como(app_real, correo: str):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


def cita(agenda, inicio=0, fin=30, **cambios) -> dict:
    cuerpo = {
        "paciente_id": str(agenda["paciente"]),
        "medico_id": str(agenda["medico"]),
        "sede_id": str(agenda["sede"]),
        "inicio": inicio if isinstance(inicio, str) else hora(inicio),
        "fin": fin if isinstance(fin, str) else hora(fin),
        "tipo": "consulta",
    }
    return {**cuerpo, **cambios}


def asistente(app_real, agenda):
    return como(app_real, agenda["correo_asistente"])


def test_convierte_solicitud_en_paciente_y_cita(app_real, admin, agenda):
    cuerpo = cita(agenda)
    del cuerpo["paciente_id"]
    cuerpo["solicitud_id"] = str(agenda["solicitud"])

    respuesta = asistente(app_real, agenda).post("/api/citas", json=cuerpo)

    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["estado"] == "por_confirmar"
    paciente = uno(
        admin,
        "SELECT jsonb_build_object('nombre', nombre, 'telefono', telefono) FROM pacientes WHERE id = :p",
        p=respuesta.json()["paciente_id"],
    )
    assert paciente == {"nombre": "Carla Solicitante Ficticia", "telefono": "55 2222 1111"}
    solicitud = uno(
        admin,
        "SELECT jsonb_build_object('estado', estado, 'paciente', paciente_id::text) FROM solicitudes WHERE id = :s",
        s=agenda["solicitud"],
    )
    assert solicitud == {"estado": "convertida", "paciente": respuesta.json()["paciente_id"]}
    evento = uno(
        admin,
        "SELECT datos FROM eventos WHERE consultorio_id = :c AND tipo = 'cita.creada'",
        c=agenda["consultorio"],
    )
    assert evento["cita_id"] == respuesta.json()["id"]
    assert "Carla" not in str(evento)  # solo ids: NOTIFY ignora RLS


def test_liga_a_un_paciente_existente_si_se_indica(app_real, admin, agenda):
    cuerpo = cita(agenda, solicitud_id=str(agenda["solicitud"]))

    respuesta = asistente(app_real, agenda).post("/api/citas", json=cuerpo)

    assert respuesta.status_code == 201
    assert respuesta.json()["paciente_id"] == str(agenda["paciente"])
    assert (
        uno(
            admin,
            "SELECT count(*) FROM pacientes WHERE consultorio_id = :c",
            c=agenda["consultorio"],
        )
        == 1
    )


def test_un_telefono_repetido_pide_confirmar_antes_de_crear_otro_paciente(app_real, admin, agenda):
    with admin.begin() as c:
        insertar(
            c, "pacientes", consultorio_id=agenda["consultorio"], nombre="Otra Persona Ficticia",
            telefono="(55) 2222-1111",
        )  # fmt: skip
    cuerpo = cita(agenda)
    del cuerpo["paciente_id"]
    cuerpo["solicitud_id"] = str(agenda["solicitud"])
    puerta = asistente(app_real, agenda)

    primera = puerta.post("/api/citas", json=cuerpo)
    segunda = puerta.post("/api/citas", json={**cuerpo, "confirmar_duplicado": True})

    assert (
        primera.status_code == 409
        and primera.json()["duplicados"][0]["nombre"] == "Otra Persona Ficticia"
    )
    assert segunda.status_code == 201


def test_rechaza_cita_empalmada(app_real, agenda):
    puerta = asistente(app_real, agenda)
    assert puerta.post("/api/citas", json=cita(agenda, 0, 30)).status_code == 201

    solapada = puerta.post("/api/citas", json=cita(agenda, 15, 45))

    assert solapada.status_code == 409
    assert "ocupado" in solapada.json()["detail"]


def test_permite_cita_que_empieza_cuando_otra_termina(app_real, agenda):
    puerta = asistente(app_real, agenda)
    assert puerta.post("/api/citas", json=cita(agenda, 0, 30)).status_code == 201

    pegada = puerta.post("/api/citas", json=cita(agenda, 30, 60))
    otro_medico = puerta.post(
        "/api/citas", json=cita(agenda, 0, 30, medico_id=str(agenda["medico2"]))
    )

    assert pegada.status_code == 201  # [inicio, fin): el fin no ocupa el hueco
    assert otro_medico.status_code == 201  # el empalme es por médico


def test_una_cita_cancelada_libera_el_hueco(app_real, agenda):
    puerta = asistente(app_real, agenda)
    primera = puerta.post("/api/citas", json=cita(agenda, 0, 30)).json()

    assert puerta.post(f"/api/citas/{primera['id']}/cancelar").status_code == 200
    assert puerta.post("/api/citas", json=cita(agenda, 0, 30)).status_code == 201


def test_reprogramar_respeta_empalmes(app_real, agenda):
    puerta = asistente(app_real, agenda)
    primera = puerta.post("/api/citas", json=cita(agenda, 0, 30)).json()
    segunda = puerta.post("/api/citas", json=cita(agenda, 60, 90)).json()

    choque = puerta.patch(f"/api/citas/{segunda['id']}", json={"inicio": hora(10), "fin": hora(40)})
    libre = puerta.patch(f"/api/citas/{segunda['id']}", json={"inicio": hora(30), "fin": hora(60)})
    misma = puerta.patch(f"/api/citas/{primera['id']}", json={"inicio": hora(5), "fin": hora(25)})

    assert choque.status_code == 409
    assert libre.status_code == 200 and libre.json()["inicio"].startswith("2027-03-01T09:30")
    assert misma.status_code == 200  # no choca consigo misma


def test_confirmar_y_estados_invalidos(app_real, agenda):
    puerta = asistente(app_real, agenda)
    creada = puerta.post("/api/citas", json=cita(agenda)).json()

    assert puerta.post(f"/api/citas/{creada['id']}/confirmar").json()["estado"] == "confirmada"
    puerta.post(f"/api/citas/{creada['id']}/cancelar")
    assert puerta.post(f"/api/citas/{creada['id']}/confirmar").status_code == 409
    assert (
        puerta.patch(
            f"/api/citas/{creada['id']}", json={"inicio": hora(60), "fin": hora(90)}
        ).status_code
        == 409
    )


def test_fin_antes_del_inicio_se_rechaza(app_real, agenda):
    assert (
        asistente(app_real, agenda).post("/api/citas", json=cita(agenda, 30, 30)).status_code == 422
    )


def test_una_solicitud_ya_convertida_no_se_convierte_otra_vez(app_real, agenda):
    puerta = asistente(app_real, agenda)
    cuerpo = cita(agenda, solicitud_id=str(agenda["solicitud"]))
    assert puerta.post("/api/citas", json=cuerpo).status_code == 201

    repetida = puerta.post("/api/citas", json={**cuerpo, "inicio": hora(120), "fin": hora(150)})

    assert repetida.status_code == 409


def test_otro_consultorio_no_ve_ni_toca_las_citas(app_real, admin, agenda):
    creada = asistente(app_real, agenda).post("/api/citas", json=cita(agenda)).json()
    otro = como(app_real, crear_consultorio(admin)["correo_asistente"])

    assert otro.get("/api/citas", params={"desde": hora(-60), "hasta": hora(600)}).json() == []
    assert otro.post(f"/api/citas/{creada['id']}/cancelar").status_code == 404
    assert (
        otro.patch(
            f"/api/citas/{creada['id']}", json={"inicio": hora(5), "fin": hora(25)}
        ).status_code
        == 404
    )


def test_listar_por_rango_con_nombre_del_paciente(app_real, agenda):
    puerta = asistente(app_real, agenda)
    puerta.post("/api/citas", json=cita(agenda, 0, 30))
    puerta.post("/api/citas", json=cita(agenda, 24 * 60, 24 * 60 + 30))

    dia = puerta.get("/api/citas", params={"desde": hora(-60), "hasta": hora(12 * 60)}).json()

    assert len(dia) == 1 and dia[0]["paciente_nombre"] == "Paciente Ficticia"


def test_opciones_lista_medicos_y_sedes_del_consultorio(app_real, agenda):
    opciones = asistente(app_real, agenda).get("/api/citas/opciones").json()

    assert {m["id"] for m in opciones["medicos"]} == {str(agenda["medico"]), str(agenda["medico2"])}
    assert [s["id"] for s in opciones["sedes"]] == [str(agenda["sede"])]


def test_formulario_no_cambia_el_estado_de_un_paciente_con_registros(app_real, admin, agenda):
    # P2c: el consentimiento de la solicitud solo se liga a un paciente que aún no tiene registros.
    with admin.begin() as c:
        aviso = insertar(
            c, "avisos_privacidad", consultorio_id=agenda["consultorio"], version=1, texto="Aviso ficticio",
            finalidades=json.dumps(["atencion"]),
        )  # fmt: skip
        for sujeto in ({"paciente_id": agenda["paciente"]}, {"solicitud_id": agenda["solicitud"]}):
            insertar(
                c, "consentimientos", consultorio_id=agenda["consultorio"], tipo="otorgamiento",
                aviso_id=aviso, decisiones=json.dumps({"atencion": "aceptada"}), medio="presencial", **sujeto,
            )  # fmt: skip

    cuerpo = cita(agenda, solicitud_id=str(agenda["solicitud"]))
    assert asistente(app_real, agenda).post("/api/citas", json=cuerpo).status_code == 201

    ligados = uno(
        admin,
        "SELECT count(*) FROM consentimientos WHERE solicitud_id = :s AND paciente_id IS NOT NULL",
        s=agenda["solicitud"],
    )
    assert (
        ligados == 0
    )  # el paciente ya tenía registros: el del formulario se queda en la solicitud


def test_el_consentimiento_del_formulario_pasa_al_paciente_nuevo(app_real, admin, agenda):
    with admin.begin() as c:
        aviso = insertar(
            c, "avisos_privacidad", consultorio_id=agenda["consultorio"], version=1, texto="Aviso ficticio",
            finalidades=json.dumps(["atencion"]),
        )  # fmt: skip
        insertar(
            c, "consentimientos", consultorio_id=agenda["consultorio"], tipo="otorgamiento",
            aviso_id=aviso, decisiones=json.dumps({"atencion": "aceptada"}), medio="formulario",
            solicitud_id=agenda["solicitud"],
        )  # fmt: skip
    cuerpo = cita(agenda)
    del cuerpo["paciente_id"]
    cuerpo["solicitud_id"] = str(agenda["solicitud"])

    respuesta = asistente(app_real, agenda).post("/api/citas", json=cuerpo)

    ligado = uno(
        admin,
        "SELECT paciente_id::text FROM consentimientos WHERE solicitud_id = :s",
        s=agenda["solicitud"],
    )
    assert ligado == respuesta.json()["paciente_id"]


def _consentimiento_de_la_solicitud(admin, agenda):
    with admin.begin() as c:
        aviso = insertar(
            c, "avisos_privacidad", consultorio_id=agenda["consultorio"], version=1, texto="Aviso ficticio",
            finalidades=json.dumps(["atencion", "ia_terceros"]),
        )  # fmt: skip
        insertar(
            c, "consentimientos", consultorio_id=agenda["consultorio"], tipo="otorgamiento",
            aviso_id=aviso, decisiones=json.dumps({"atencion": "aceptada", "ia_terceros": "aceptada"}),
            medio="formulario", solicitud_id=agenda["solicitud"],
        )  # fmt: skip


def _ligados(admin, agenda) -> int:
    return uno(
        admin,
        "SELECT count(*) FROM consentimientos WHERE solicitud_id = :s AND paciente_id IS NOT NULL",
        s=agenda["solicitud"],
    )


def test_un_paciente_existente_sin_registros_no_hereda_el_consentimiento_del_formulario(
    app_real, admin, agenda
):
    # El formulario es público y no identifica a quien lo llena: no puede dar consentimiento a una ficha ajena.
    _consentimiento_de_la_solicitud(admin, agenda)
    cuerpo = cita(
        agenda, solicitud_id=str(agenda["solicitud"])
    )  # paciente_id = ficha existente sin registros

    assert asistente(app_real, agenda).post("/api/citas", json=cuerpo).status_code == 201

    assert _ligados(admin, agenda) == 0


def test_un_duplicado_confirmado_no_hereda_el_consentimiento_del_formulario(
    app_real, admin, agenda
):
    _consentimiento_de_la_solicitud(admin, agenda)
    with admin.begin() as c:
        insertar(
            c, "pacientes", consultorio_id=agenda["consultorio"], nombre="Otra Persona Ficticia",
            telefono="55 2222 1111",
        )  # fmt: skip
    cuerpo = cita(agenda, confirmar_duplicado=True)
    del cuerpo["paciente_id"]
    cuerpo["solicitud_id"] = str(agenda["solicitud"])

    assert asistente(app_real, agenda).post("/api/citas", json=cuerpo).status_code == 201

    assert _ligados(admin, agenda) == 0


def test_get_con_horas_sin_zona_se_rechaza_con_422(app_real, agenda):
    puerta = asistente(app_real, agenda)

    mezcla = puerta.get("/api/citas", params={"desde": "2027-03-01T00:00:00", "hasta": hora(600)})

    assert mezcla.status_code == 422


def test_una_cita_no_puede_durar_mas_de_doce_horas_ni_ir_al_siglo_equivocado(app_real, agenda):
    puerta = asistente(app_real, agenda)

    larga = puerta.post("/api/citas", json=cita(agenda, 0, 13 * 60))
    lejana = puerta.post(
        "/api/citas",
        json=cita(agenda, inicio="2999-01-01T09:00:00+00:00", fin="2999-01-01T09:30:00+00:00"),
    )

    assert larga.status_code == 422 and lejana.status_code == 422

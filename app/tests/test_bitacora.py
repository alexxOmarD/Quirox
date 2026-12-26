"""Bitácora de auditoría y de sugerencias de IA (QRX-011, IDEA.md §6 y §9).

Contra PostgreSQL con una cuenta que solo es miembro de `quirox_app`, como `test_aislamiento`.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.routing import iter_route_contexts
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import SesionApp, fijar_consultorio
from app.main import app
from app.services import auth, bitacora
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    motor_app,
    uno,
)

# ruff: noqa: F811

HUELLA = b"audio-ficticio"
DICTADO = "El paciente ficticio refiere dolor de cabeza intenso desde ayer"


@pytest.fixture
def otro(admin):
    return crear_consultorio(admin)


def quien(datos, rol="medico") -> auth.UsuarioSesion:
    return auth.UsuarioSesion(datos[rol], "Persona Ficticia", rol, datos["consultorio"])


def sesion(motor_app, datos) -> SesionApp:
    db = SesionApp(motor_app)
    fijar_consultorio(db, datos["consultorio"])
    return db


def sugerir(db, datos, **cambios):
    argumentos = {
        "funcion": "dictado_nota",
        "recurso_tipo": "consulta",
        "recurso_id": uuid.uuid4(),
        "sugerencia": {"motivo": DICTADO},
        "proveedor": "proveedor-ficticio",
        "modelo": "modelo-ficticio",
        "version_instrucciones": "v1",
        "entrada": HUELLA,
        "transcripcion": DICTADO,
    }
    return bitacora.registrar_ia(db, quien(datos), **{**argumentos, **cambios})


def test_registra_quien_hizo_que_y_cuando(admin, motor_app, datos):
    recurso = uuid.uuid4()
    antes = datetime.now(UTC) - timedelta(seconds=5)

    with sesion(motor_app, datos) as db:
        bitacora.registrar(db, quien(datos), "nota.firmada", "consulta", recurso)
        db.commit()

    fila = uno(
        admin,
        "SELECT row_to_json(b) FROM bitacora b WHERE recurso_id = :r",
        r=recurso,
    )
    assert fila["consultorio_id"] == str(datos["consultorio"])
    assert fila["usuario_id"] == str(datos["medico"])
    assert fila["accion"] == "nota.firmada"
    assert fila["recurso_tipo"] == "consulta"
    assert datetime.fromisoformat(fila["creada_en"]) > antes


def test_registrar_no_confirma_por_su_cuenta(admin, motor_app, datos):
    recurso = uuid.uuid4()

    with sesion(motor_app, datos) as db:
        bitacora.registrar(db, quien(datos), "nota.firmada", "consulta", recurso)
        db.rollback()  # si la acción falla y se revierte, la bitácora no afirma que ocurrió

    assert uno(admin, "SELECT count(*) FROM bitacora WHERE recurso_id = :r", r=recurso) == 0


@pytest.mark.parametrize("dato", ["texto libre", "ana@ejemplo.test", {"a": 1}, 1.5])
def test_datos_que_no_son_ids_se_rechazan(motor_app, datos, dato):
    with sesion(motor_app, datos) as db, pytest.raises(TypeError):
        bitacora.registrar(db, quien(datos), "nota.firmada", datos={"campo": dato})


def test_sugerencia_de_ia_guarda_su_resultado(admin, motor_app, datos):
    with sesion(motor_app, datos) as db:
        solicitud = sugerir(db, datos)
        db.commit()
        solicitud_id = solicitud.id

    pendiente = uno(
        admin, "SELECT row_to_json(s) FROM solicitudes_ia s WHERE id = :i", i=solicitud_id
    )
    assert pendiente["resultado"] is None
    assert pendiente["funcion"] == "dictado_nota"
    assert pendiente["sugerencia"] == {"motivo": DICTADO}
    assert pendiente["usuario_id"] == str(datos["medico"])
    assert pendiente["consultorio_id"] == str(datos["consultorio"])
    assert len(pendiente["entrada_sha256"]) == 64  # la entrada se guarda como huella

    with sesion(motor_app, datos) as db:
        bitacora.resolver_ia(db, quien(datos), solicitud_id, "editada", {"motivo": "editada"})
        db.commit()

    resuelta = uno(
        admin, "SELECT row_to_json(s) FROM solicitudes_ia s WHERE id = :i", i=solicitud_id
    )
    assert resuelta["resultado"] == "editada"
    assert resuelta["resultado_por_campo"] == {"motivo": "editada"}
    assert resuelta["resuelta_por"] == str(datos["medico"])
    assert resuelta["resuelta_en"] is not None
    # Cada paso también deja una línea en la bitácora, solo con ids.
    acciones = uno(
        admin,
        "SELECT json_agg(accion ORDER BY creada_en) FROM bitacora WHERE recurso_id = :i",
        i=solicitud_id,
    )
    assert acciones == ["ia.sugerida", "ia.editada"]


def test_una_sugerencia_se_resuelve_una_sola_vez(admin, motor_app, datos):
    with sesion(motor_app, datos) as db:
        solicitud_id = sugerir(db, datos).id
        db.commit()
        bitacora.resolver_ia(db, quien(datos), solicitud_id, "aceptada")
        db.commit()

    with sesion(motor_app, datos) as db, pytest.raises(bitacora.YaResuelta):
        bitacora.resolver_ia(db, quien(datos), solicitud_id, "descartada")

    assert uno(admin, "SELECT resultado FROM solicitudes_ia WHERE id = :i", i=solicitud_id) == (
        "aceptada"
    )


def test_resultado_de_ia_invalido_se_rechaza(motor_app, datos):
    with sesion(motor_app, datos) as db:
        solicitud_id = sugerir(db, datos).id
        db.commit()
        with pytest.raises(ValueError):
            bitacora.resolver_ia(db, quien(datos), solicitud_id, "ignorada")


def test_no_resuelve_sugerencias_de_otro_consultorio(motor_app, datos, otro):
    with sesion(motor_app, datos) as db:
        solicitud_id = sugerir(db, datos).id
        db.commit()

    with sesion(motor_app, otro) as db, pytest.raises(bitacora.NoEncontrada):
        bitacora.resolver_ia(db, quien(otro), solicitud_id, "aceptada")


def test_bitacora_no_se_puede_modificar(admin, motor_app, datos):
    with sesion(motor_app, datos) as db:
        bitacora.registrar(db, quien(datos), "nota.firmada", "consulta", uuid.uuid4())
        db.commit()
    rutas = [
        c for c in iter_route_contexts(app.routes) if (c.path or "").startswith("/api/bitacora")
    ]

    # Ni la aplicación ni nadie con su cuenta puede cambiar o borrar una línea.
    for sentencia in ("UPDATE bitacora SET accion = 'otra'", "DELETE FROM bitacora"):
        with sesion(motor_app, datos) as db, pytest.raises(DBAPIError):
            db.execute(text(sentencia))
    assert rutas
    assert {m for r in rutas for m in r.methods or ()} == {"GET"}
    assert uno(admin, "SELECT count(*) FROM bitacora WHERE accion = 'otra'") == 0


def test_medico_lee_la_bitacora_de_su_consultorio(app_real, motor_app, datos, otro):
    with sesion(motor_app, datos) as db:
        bitacora.registrar(db, quien(datos), "nota.firmada", "consulta", uuid.uuid4())
        db.commit()
    with sesion(motor_app, otro) as db:
        bitacora.registrar(db, quien(otro), "ajena", "consulta", uuid.uuid4())
        db.commit()
    medico = cliente_de(app_real)
    assert entrar(medico, datos["correo_medico"]).status_code == 200

    respuesta = medico.get("/api/bitacora")

    assert respuesta.status_code == 200
    acciones = [f["accion"] for f in respuesta.json()]
    assert "nota.firmada" in acciones
    assert "ajena" not in acciones
    assert all("contrasena" not in f and "token" not in str(f) for f in respuesta.json())


def test_asistente_no_lee_la_bitacora(app_real, datos):
    asistente = cliente_de(app_real)
    assert entrar(asistente, datos["correo_asistente"]).status_code == 200

    assert asistente.get("/api/bitacora").status_code == 403


def test_la_lista_se_pagina_sin_repetir(app_real, motor_app, datos):
    with sesion(motor_app, datos) as db:
        for i in range(5):
            bitacora.registrar(db, quien(datos), f"paso.{'abcde'[i]}", "consulta", uuid.uuid4())
        db.commit()
    medico = cliente_de(app_real)
    assert entrar(medico, datos["correo_medico"]).status_code == 200

    primera = medico.get("/api/bitacora", params={"limite": 2}).json()
    ultima = primera[-1]
    segunda = medico.get(
        "/api/bitacora",
        params={"limite": 2, "antes": ultima["creada_en"], "antes_id": ultima["id"]},
    ).json()

    assert len(primera) == len(segunda) == 2
    assert not {f["id"] for f in primera} & {f["id"] for f in segunda}
    assert medico.get("/api/bitacora", params={"limite": 1000}).status_code == 422


def test_ningun_dato_de_salud_llega_a_los_logs(motor_app, datos, caplog):
    caplog.set_level(logging.DEBUG)

    with sesion(motor_app, datos) as db:
        solicitud_id = sugerir(db, datos).id
        bitacora.resolver_ia(db, quien(datos), solicitud_id, "aceptada")
        db.commit()

    assert "dolor de cabeza" not in caplog.text
    assert HUELLA.decode() not in caplog.text


@pytest.mark.parametrize(
    "argumentos",
    [
        {"que": "login.ana@ejemplo.test"},
        {"que": "nota.firmada", "recurso_tipo": "Consulta de Ana"},
        {"que": "x" * 65},
    ],
)
def test_accion_y_recurso_son_nombres_fijos(motor_app, datos, argumentos):
    with sesion(motor_app, datos) as db, pytest.raises(ValueError):
        bitacora.registrar(db, quien(datos), **argumentos)


def test_una_clave_con_datos_personales_se_rechaza_sin_repetirla(motor_app, datos):
    with sesion(motor_app, datos) as db, pytest.raises(TypeError) as error:
        bitacora.registrar(db, quien(datos), "nota.firmada", datos={"ana@ejemplo.test": True})
    assert "ana@" not in str(error.value)

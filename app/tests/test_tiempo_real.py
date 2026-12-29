"""Tiempo real (QRX-010): WebSocket autenticado con respaldo por sondeo, sobre LISTEN/NOTIFY real.

Van contra PostgreSQL con una cuenta que solo es miembro de `quirox_app`, igual que
`test_aislamiento`: así RLS decide qué se relee y qué no.
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from threading import Thread

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import settings
from app.db import SesionApp, fijar_consultorio
from app.services import tiempo_real
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    COOKIE,
    ORIGEN,
    admin,
    app_real,
    cambiar,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    motor_app,
    uno,
)
from app.tests.test_dos_pasos import activar_2fa

# ruff: noqa: F811

RUTA_WS = "/api/ws"


@pytest.fixture
def otro(admin):
    return crear_consultorio(admin)


def sesion_de(app_real, correo: str) -> str:
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta.cookies[COOKIE]


def conectar(app_real, token: str | None, origen: str | None = ORIGEN):
    """WebSocket como lo abre el navegador: cookie y `Origin` en el handshake."""
    cabeceras = {}
    if origen is not None:
        cabeceras["Origin"] = origen
    if token is not None:
        cabeceras["Cookie"] = f"{COOKIE}={token}"
    # Cliente sin cabeceras por defecto: así se puede probar la falta de `Origin`.
    return TestClient(app_real, base_url=ORIGEN).websocket_connect(RUTA_WS, headers=cabeceras)


def abrir(ws) -> None:
    """Espera `conectado`: hasta entonces el LISTEN puede no estar activo y el evento se perdería."""
    assert ws.receive_json() == {"tipo": "conectado"}


def emitir(motor_app, consultorio, tipo="solicitud.creada", datos=None, *, confirmar=True) -> dict:
    with SesionApp(motor_app) as db:
        fijar_consultorio(db, consultorio)
        evento = tiempo_real.publicar(db, tipo, datos or {"solicitud_id": str(uuid.uuid4())})
        if confirmar:
            db.commit()
        else:
            db.rollback()
    return evento


def test_evento_llega_a_usuarios_del_mismo_consultorio(app_real, motor_app, datos):
    medico = sesion_de(app_real, datos["correo_medico"])
    asistente = sesion_de(app_real, datos["correo_asistente"])
    with conectar(app_real, medico) as ws_medico, conectar(app_real, asistente) as ws_asistente:
        abrir(ws_medico)
        abrir(ws_asistente)
        solicitud = str(uuid.uuid4())

        evento = emitir(motor_app, datos["consultorio"], datos={"solicitud_id": solicitud})

        esperado = {
            "evento_id": str(evento["evento_id"]),
            "tipo": "solicitud.creada",
            "solicitud_id": solicitud,
        }
        assert ws_medico.receive_json() == esperado
        assert ws_asistente.receive_json() == esperado


def test_evento_no_llega_a_otro_consultorio(app_real, motor_app, admin, datos, otro):
    token = sesion_de(app_real, datos["correo_medico"])
    with conectar(app_real, token) as ws:
        abrir(ws)
        ajeno = emitir(motor_app, otro["consultorio"])
        # Un NOTIFY que dice «consultorio A» pero apunta a un evento de B: lo relee RLS y no sale.
        falso = json.dumps(
            {"consultorio_id": str(datos["consultorio"]), "evento_id": str(ajeno["evento_id"])}
        )
        cambiar(admin, "SELECT pg_notify('quirox_eventos', :p)", p=falso)
        propio = emitir(motor_app, datos["consultorio"])

        # NOTIFY entrega en orden: si algo se hubiera colado, llegaría antes que el propio.
        recibido = ws.receive_json()

        assert recibido["evento_id"] == str(propio["evento_id"])


def test_evento_de_una_transaccion_revertida_no_se_envia(app_real, motor_app, datos):
    token = sesion_de(app_real, datos["correo_medico"])
    with conectar(app_real, token) as ws:
        abrir(ws)
        emitir(motor_app, datos["consultorio"], confirmar=False)
        confirmado = emitir(motor_app, datos["consultorio"])

        assert ws.receive_json()["evento_id"] == str(confirmado["evento_id"])


def rechazado(app_real, token: str | None, origen: str | None = ORIGEN) -> None:
    """El handshake se rechaza: abrir la conexión falla antes de aceptar nada."""
    aceptado = False
    with pytest.raises(WebSocketDisconnect), conectar(app_real, token, origen):
        aceptado = True
    assert not aceptado, "el servidor aceptó el WebSocket"


def test_websocket_sin_sesion_es_rechazado(app_real, datos):
    rechazado(app_real, None)
    rechazado(app_real, "token-inventado")


def test_websocket_de_otro_origen_es_rechazado(app_real, datos):
    token = sesion_de(app_real, datos["correo_medico"])
    rechazado(app_real, token, "https://malo.test")
    rechazado(app_real, token, None)


def test_sesion_revocada_cierra_el_websocket(app_real, admin, datos, monkeypatch):
    monkeypatch.setattr(tiempo_real, "REVALIDAR_S", 0.2)
    token = sesion_de(app_real, datos["correo_medico"])
    with conectar(app_real, token) as ws:
        abrir(ws)
        cambiar(admin, "UPDATE sesiones SET revocada_en = now() WHERE usuario_id = :u",
                u=datos["medico"])  # fmt: skip

        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_sondeo_devuelve_eventos_desde_un_cursor(app_real, motor_app, admin, datos, otro):
    token = sesion_de(app_real, datos["correo_medico"])
    puerta = cliente_de(app_real)
    puerta.cookies.set(COOKIE, token)
    viejo = emitir(motor_app, datos["consultorio"])
    nuevo = emitir(motor_app, datos["consultorio"], "cita.creada",
                   {"cita_id": str(uuid.uuid4()), "paciente_id": str(uuid.uuid4())})  # fmt: skip
    ajeno = emitir(motor_app, otro["consultorio"])
    # El dueño puede fechar hacia atrás; la aplicación no.
    cambiar(admin, "UPDATE eventos SET creado_en = now() - interval '1 hour' WHERE id = :e",
            e=viejo["evento_id"])  # fmt: skip
    desde = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()

    respuesta = puerta.get("/api/eventos", params={"desde": desde})

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    ids = [e["evento_id"] for e in cuerpo["eventos"]]
    assert ids == [str(nuevo["evento_id"])]
    assert str(ajeno["evento_id"]) not in ids
    assert cuerpo["eventos"][0]["tipo"] == "cita.creada"
    assert "cita_id" in cuerpo["eventos"][0]
    # El cursor sirve para la siguiente consulta y no pierde nada de lo ya devuelto.
    de_nuevo = puerta.get("/api/eventos", params={"desde": cuerpo["cursor"]}).json()
    assert str(viejo["evento_id"]) not in [e["evento_id"] for e in de_nuevo["eventos"]]


def test_sondeo_sin_cursor_solo_entrega_el_cursor_inicial(app_real, motor_app, datos):
    puerta = cliente_de(app_real)
    puerta.cookies.set(COOKIE, sesion_de(app_real, datos["correo_asistente"]))
    emitir(motor_app, datos["consultorio"])

    cuerpo = puerta.get("/api/eventos").json()

    assert cuerpo["eventos"] == []
    assert datetime.fromisoformat(cuerpo["cursor"]).tzinfo is not None


def test_sondeo_sin_sesion_responde_401(app_real):
    assert cliente_de(app_real).get("/api/eventos").status_code == 401


def test_avisos_falsos_o_mal_formados_no_envian_nada(app_real, motor_app, admin, datos, otro):
    token = sesion_de(app_real, datos["correo_medico"])
    with conectar(app_real, token) as ws:
        abrir(ws)
        inexistente = {"consultorio_id": str(datos["consultorio"]), "evento_id": str(uuid.uuid4())}
        ajeno = emitir(motor_app, otro["consultorio"])
        de_otro = {"consultorio_id": str(otro["consultorio"]), "evento_id": str(ajeno["evento_id"])}
        for aviso in (json.dumps(inexistente), json.dumps(de_otro), "no es json", "{}", "[1]"):
            cambiar(admin, "SELECT pg_notify('quirox_eventos', :p)", p=aviso)
        propio = emitir(motor_app, datos["consultorio"])

        assert ws.receive_json()["evento_id"] == str(propio["evento_id"])


def test_datos_no_pueden_pisar_el_id_ni_el_tipo(motor_app, datos):
    with SesionApp(motor_app) as db:
        fijar_consultorio(db, datos["consultorio"])
        with pytest.raises(ValueError):
            tiempo_real.publicar(db, "solicitud.creada", {"tipo": "conectado"})


def test_abrir_el_websocket_no_alarga_la_sesion(app_real, admin, datos):
    # Si el handshake contara como actividad, una pestaña abierta mantendría la sesión para siempre.
    token = sesion_de(app_real, datos["correo_medico"])
    cambiar(admin, "UPDATE sesiones SET usada_en = now() - interval '10 minutes' "
            "WHERE usuario_id = :u", u=datos["medico"])  # fmt: skip
    antes = uno(admin, "SELECT usada_en FROM sesiones WHERE usuario_id = :u", u=datos["medico"])

    with conectar(app_real, token) as ws:
        abrir(ws)

    assert (
        uno(admin, "SELECT usada_en FROM sesiones WHERE usuario_id = :u", u=datos["medico"])
        == antes
    )


def test_un_lote_grande_llega_completo_aunque_toque_revalidar(
    app_real, motor_app, datos, monkeypatch
):
    """Antes, al cumplirse REVALIDAR_S a mitad de un lote, el resto se descartaba."""
    monkeypatch.setattr(tiempo_real, "REVALIDAR_S", 0.01)
    token = sesion_de(app_real, datos["correo_medico"])
    with conectar(app_real, token) as ws:
        abrir(ws)
        with SesionApp(motor_app) as db:
            fijar_consultorio(db, datos["consultorio"])
            enviados = [
                str(tiempo_real.publicar(db, "solicitud.creada", {"n": i})["evento_id"])
                for i in range(60)
            ]
            db.commit()  # los 60 avisos salen juntos, en un solo lote

        # Con el defecto, el resto del lote nunca llega y `receive_json` esperaría para siempre:
        # se lee en un hilo aparte y se falla por plazo, no por quedarse colgada la prueba.
        recibidos: list[str] = []

        def leer() -> None:
            for _ in enviados:
                recibidos.append(ws.receive_json()["evento_id"])

        lector = Thread(target=leer, daemon=True)
        lector.start()
        lector.join(timeout=10)

        assert recibidos == enviados


def test_ws_rechaza_al_medico_sin_segundo_paso(app_real, datos, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    rechazado(app_real, sesion_de(app_real, datos["correo_medico"]))


def test_ws_acepta_al_medico_con_segundo_paso(app_real, admin, datos, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    token = sesion_de(app_real, datos["correo_medico"])
    activar_2fa(admin, datos)  # la misma sesión: no hace falta volver a entrar
    with conectar(app_real, token) as ws:
        abrir(ws)


def test_ws_no_pide_segundo_paso_a_la_asistente(app_real, datos, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    with conectar(app_real, sesion_de(app_real, datos["correo_asistente"])) as ws:
        abrir(ws)


def test_ws_abierto_se_cierra_si_falta_el_segundo_paso(app_real, datos, monkeypatch):
    monkeypatch.setattr(tiempo_real, "REVALIDAR_S", 0.2)
    with conectar(app_real, sesion_de(app_real, datos["correo_medico"])) as ws:
        abrir(ws)
        monkeypatch.setattr(settings, "exigir_dos_pasos", True)
        cierres = []

        def leer():
            try:
                ws.receive_json()
            except WebSocketDisconnect as cierre:
                cierres.append(cierre.code)

        lector = Thread(target=leer, daemon=True)
        lector.start()
        lector.join(timeout=5)

        assert cierres == [tiempo_real.CIERRE_POLITICA]

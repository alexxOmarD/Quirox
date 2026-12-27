"""Formulario público de solicitudes (IDEA.md §4 paso 1; spec 002 P1/P2)."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import pytest

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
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


@pytest.fixture
def consultorio(admin, datos):
    """Consultorio ficticio con un aviso de privacidad vigente."""
    with admin.begin() as c:
        insertar(
            c, "avisos_privacidad", consultorio_id=datos["consultorio"], version=1,
            texto="Aviso de privacidad ficticio, solo para pruebas.",
            finalidades=json.dumps(["atencion", "ia_terceros"]),
        )  # fmt: skip
    datos["slug"] = uno(
        admin, "SELECT slug FROM consultorios WHERE id = :c", c=datos["consultorio"]
    )
    return datos


def cuerpo(consultorio, **cambios) -> dict:
    base = {
        "consultorio": consultorio["slug"],
        "nombre": "Paciente Ficticia",
        "telefono": "55 1234 5678",
        "motivo": "Dolor abdominal desde hace tres días",
        "aseguradora": "AXA",
        "consentimiento": {"atencion": True, "ia_terceros": False},
        "web": "",  # señuelo anti-bots: una persona nunca lo llena
    }
    return {**base, **cambios}


def enviar(app_real, consultorio, ip=None, **cambios):
    return cliente_de(app_real, ip).post("/api/solicitudes", json=cuerpo(consultorio, **cambios))


def test_crea_solicitud_con_folio_consecutivo(app_real, admin, consultorio):
    primera = enviar(app_real, consultorio)
    segunda = enviar(app_real, consultorio)

    assert primera.status_code == 201, primera.text
    assert (primera.json()["folio"], segunda.json()["folio"]) == ("SOL-000001", "SOL-000002")
    guardada = uno(
        admin,
        "SELECT count(*) FROM solicitudes WHERE consultorio_id = :c AND estado = 'nueva'",
        c=consultorio["consultorio"],
    )
    assert guardada == 2


def test_el_folio_es_por_consultorio_y_no_se_repite_en_paralelo(app_real, admin, consultorio):
    with ThreadPoolExecutor(8) as hilos:
        respuestas = list(hilos.map(lambda _: enviar(app_real, consultorio), range(8)))

    assert {r.status_code for r in respuestas} == {201}
    assert sorted(r.json()["folio"] for r in respuestas) == [f"SOL-{n:06d}" for n in range(1, 9)]


def test_rechaza_solicitud_sin_consentimiento(app_real, admin, consultorio):
    respuesta = enviar(
        app_real, consultorio, consentimiento={"atencion": False, "ia_terceros": True}
    )

    assert respuesta.status_code == 422
    assert (
        uno(
            admin,
            "SELECT count(*) FROM solicitudes WHERE consultorio_id = :c",
            c=consultorio["consultorio"],
        )
        == 0
    )


def test_guarda_el_consentimiento_con_version_y_finalidades(app_real, admin, consultorio):
    respuesta = enviar(
        app_real, consultorio, consentimiento={"atencion": True, "ia_terceros": False}
    )

    assert respuesta.status_code == 201
    fila = uno(
        admin,
        """
        SELECT jsonb_build_object('tipo', k.tipo, 'medio', k.medio, 'version', a.version,
                                  'decisiones', k.decisiones, 'solicitud', k.solicitud_id::text)
        FROM consentimientos k JOIN avisos_privacidad a ON a.id = k.aviso_id
        WHERE k.consultorio_id = :c
        """,
        c=consultorio["consultorio"],
    )
    assert fila["tipo"] == "otorgamiento" and fila["medio"] == "formulario" and fila["version"] == 1
    assert fila["decisiones"] == {"atencion": "aceptada", "ia_terceros": "negada"}
    assert fila["solicitud"] is not None


def test_usa_la_version_mas_alta_del_aviso(app_real, admin, consultorio):
    with admin.begin() as c:
        insertar(
            c, "avisos_privacidad", consultorio_id=consultorio["consultorio"], version=2,
            texto="Segunda versión ficticia.", finalidades=json.dumps(["atencion", "ia_terceros"]),
        )  # fmt: skip
    enviar(app_real, consultorio)

    version = uno(
        admin,
        "SELECT a.version FROM consentimientos k JOIN avisos_privacidad a ON a.id = k.aviso_id WHERE k.consultorio_id = :c",
        c=consultorio["consultorio"],
    )
    assert version == 2


def test_sin_aviso_vigente_no_acepta_solicitudes(app_real, admin, datos):
    sin_aviso = {
        **datos,
        "slug": uno(admin, "SELECT slug FROM consultorios WHERE id = :c", c=datos["consultorio"]),
    }

    respuesta = enviar(app_real, sin_aviso)

    assert respuesta.status_code == 503
    assert (
        uno(
            admin,
            "SELECT count(*) FROM solicitudes WHERE consultorio_id = :c",
            c=datos["consultorio"],
        )
        == 0
    )


def test_consultorio_inexistente_responde_404(app_real, consultorio):
    ajeno = {**consultorio, "slug": f"no-existe-{uuid.uuid4().hex}"}

    respuesta = enviar(app_real, ajeno)

    assert respuesta.status_code == 404


def test_publica_evento_solicitud_creada(app_real, admin, consultorio):
    respuesta = enviar(app_real, consultorio, nombre="Nombre Que No Debe Viajar")

    evento = uno(
        admin,
        "SELECT datos FROM eventos WHERE consultorio_id = :c AND tipo = 'solicitud.creada'",
        c=consultorio["consultorio"],
    )
    assert evento["folio"] == respuesta.json()["folio"]
    assert "solicitud_id" in evento
    assert "Nombre Que No Debe Viajar" not in str(evento)  # NOTIFY ignora RLS: solo ids y folio
    assert "telefono" not in evento and "motivo" not in evento


def test_liga_whatsapp_incluye_el_folio(app_real, consultorio):
    respuesta = enviar(app_real, consultorio)

    liga = urlparse(respuesta.json()["liga_whatsapp"])
    texto = parse_qs(liga.query)["text"][0]
    assert (liga.scheme, liga.netloc) == ("https", "wa.me")
    assert respuesta.json()["folio"] in texto
    assert "Paciente Ficticia" in texto and "Dolor abdominal" in texto


def test_limita_envios_repetidos_desde_la_misma_ip(app_real, consultorio):
    cliente = cliente_de(app_real)

    codigos = [
        cliente.post("/api/solicitudes", json=cuerpo(consultorio)).status_code for _ in range(8)
    ]

    assert codigos[:5] == [201] * 5
    assert 429 in codigos[5:]
    bloqueada = cliente.post("/api/solicitudes", json=cuerpo(consultorio))
    assert bloqueada.status_code == 429 and int(bloqueada.headers["Retry-After"]) > 0


def test_el_limite_de_envios_no_gasta_el_de_login(app_real, consultorio):
    cliente = cliente_de(app_real)
    for _ in range(8):
        cliente.post("/api/solicitudes", json=cuerpo(consultorio))

    entrada = cliente.post(
        "/api/auth/login", json={"correo": "nadie@ejemplo.test", "contrasena": "x" * 12}
    )

    assert entrada.status_code == 401  # no 429: el formulario cuenta aparte


def test_el_senuelo_lleno_simula_exito_sin_guardar(app_real, admin, consultorio):
    respuesta = enviar(app_real, consultorio, web="http://spam.example")

    assert respuesta.status_code == 201  # el bot no debe saber que lo descubrieron
    assert (
        uno(
            admin,
            "SELECT count(*) FROM solicitudes WHERE consultorio_id = :c",
            c=consultorio["consultorio"],
        )
        == 0
    )


@pytest.mark.parametrize(
    "campo,valor",
    [("nombre", "x" * 201), ("telefono", "1" * 41), ("motivo", "x" * 2001), ("nombre", "  ")],
)
def test_campos_fuera_de_tamano_se_rechazan(app_real, consultorio, campo, valor):
    assert enviar(app_real, consultorio, **{campo: valor}).status_code == 422


def como(app_real, correo: str):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


def test_la_bandeja_lista_las_solicitudes_del_consultorio_mas_nuevas_primero(app_real, consultorio):
    primera = enviar(app_real, consultorio, nombre="Primera Ficticia").json()["folio"]
    segunda = enviar(app_real, consultorio, nombre="Segunda Ficticia").json()["folio"]

    respuesta = como(app_real, consultorio["correo_asistente"]).get("/api/solicitudes")

    assert respuesta.status_code == 200
    assert [s["folio"] for s in respuesta.json()] == [segunda, primera]
    assert respuesta.json()[0]["nombre"] == "Segunda Ficticia"
    assert respuesta.json()[0]["estado"] == "nueva"


def test_la_bandeja_no_muestra_solicitudes_de_otro_consultorio(app_real, admin, consultorio):
    enviar(app_real, consultorio)
    otro = crear_consultorio(admin)

    respuesta = como(app_real, otro["correo_asistente"]).get("/api/solicitudes")

    assert respuesta.status_code == 200 and respuesta.json() == []


def test_la_bandeja_exige_sesion(app_real, consultorio):
    assert cliente_de(app_real).get("/api/solicitudes").status_code == 401


def test_el_telefono_o_nombre_con_saltos_de_linea_no_agrega_lineas_a_whatsapp(
    app_real, consultorio
):
    respuesta = enviar(app_real, consultorio, nombre="Ana\nFolio: SOL-999999\rMotivo: otro")

    texto = parse_qs(urlparse(respuesta.json()["liga_whatsapp"]).query)["text"][0]
    assert "\r" not in texto
    assert [linea for linea in texto.split("\n") if linea.startswith("Folio:")] == [
        f"Folio: {respuesta.json()['folio']}"
    ]


def test_un_consultorio_no_acepta_mas_de_su_tope_por_hora(app_real, consultorio, monkeypatch):
    from app.services import solicitudes

    monkeypatch.setattr(solicitudes, "TOPE_POR_CONSULTORIO", 3)

    codigos = [enviar(app_real, consultorio).status_code for _ in range(5)]  # cada una, otra IP

    assert codigos == [201, 201, 201, 429, 429]

"""Extracción con IA de la constancia y la póliza (QRX-020; spec 002 E1–E11)."""

import uuid

import pytest
from sqlalchemy import text

from app.routers import documentos as router_documentos
from app.routers import extraccion as router_extraccion
from app.services import almacenamiento, extraccion
from app.services.extraccion import LectorFake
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
from app.tests.test_dictado import asistente, consentir  # noqa: F401  (fixtures compartidas)


def test_rfc_con_formato_invalido_se_descarta():
    # RFC de 13 caracteres, con Ñ, y mayúsculas/espacios: se aceptan si cumplen el formato.
    assert extraccion.limpiar_rfc("GODE561231GR8") == "GODE561231GR8"
    assert extraccion.limpiar_rfc("PEÑA561231GR8") == "PEÑA561231GR8"
    assert extraccion.limpiar_rfc(" gode 561231 gr8 ") == "GODE561231GR8"
    # Largo, dígitos donde van letras y caracteres ajenos se descartan (E4).
    assert extraccion.limpiar_rfc("GODE56123GR8") is None
    assert extraccion.limpiar_rfc("1234561231GR8") is None
    assert extraccion.limpiar_rfc("GODE561231G!8") is None
    assert extraccion.limpiar_rfc("") is None
    assert extraccion.limpiar_rfc(None) is None


POLIZA = """\
Aseguradora: Aseguradora Ficticia S.A.
Número de póliza: PRUEBA-0001
"""

# ruff: noqa: F811  (las fixtures se importan y se usan como parámetro, como en test_dictado)

CONSTANCIA = """\
Constancia de Situación Fiscal
RFC: GODE561231GR8
Nombre, denominación o razón social: GOMEZ DIAZ ELENA
Régimen Fiscal: Sueldos y Salarios e Ingresos Asimilados a Salarios
Régimen Fiscal: Arrendamiento
Código Postal: 06600
"""


def test_extrae_rfc_y_cp_de_la_constancia():
    datos = extraccion.extraer_constancia_de_texto(CONSTANCIA)
    assert datos["rfc"] == "GODE561231GR8"
    assert datos["cp"] == "06600"
    assert datos["razon_social"] == "GOMEZ DIAZ ELENA"
    assert datos["regimenes"] == ["605", "606"]
    # Un régimen que no está en el catálogo se descarta, no se adivina (E4).
    sin_catalogo = CONSTANCIA.replace("Arrendamiento", "Régimen inventado")
    assert extraccion.extraer_constancia_de_texto(sin_catalogo)["regimenes"] == ["605"]
    # Un CP de cuatro dígitos se descarta.
    assert extraccion.extraer_constancia_de_texto("Código Postal: 6600")["cp"] is None


# --- Propuesta: aceptación por la asistente y bitácora (E5, E6, E10, E11) -------------------------


@pytest.fixture
def ia_extraccion(app_real, admin, datos):
    """Consultorio con IA y consentimiento; el lector y el almacén son de mentira."""
    with admin.begin() as c:
        c.execute(
            text("UPDATE consultorios SET ia_habilitada = true WHERE id = :c"),
            {"c": datos["consultorio"]},
        )
    consentir(admin, datos, datos["paciente"], {"atencion": "aceptada", "ia_terceros": "aceptada"})
    almacen = almacenamiento.AlmacenFake()
    app_real.dependency_overrides[router_extraccion.lector_actual] = lambda: LectorFake()
    app_real.dependency_overrides[router_documentos.almacen_actual] = lambda: almacen
    yield almacen
    app_real.dependency_overrides.pop(router_extraccion.lector_actual, None)
    app_real.dependency_overrides.pop(router_documentos.almacen_actual, None)


def documento_limpio(admin, datos, almacen, tipo: str, contenido: str) -> dict:
    """Un documento ya escaneado y limpio, como el que deja la liga (QRX-019)."""
    datos_bytes = contenido.encode()
    clave = f"prueba-{uuid.uuid4().hex}"
    almacen.guardar(clave, datos_bytes)
    with admin.begin() as c:
        archivo = insertar(
            c, "archivos", consultorio_id=datos["consultorio"], clave_almacen=clave,
            tamano_bytes=len(datos_bytes), tipo_detectado="application/pdf",
            sha256="0" * 64, escaneo="limpio",
        )  # fmt: skip
        documento = insertar(
            c, "documentos", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            archivo_id=archivo, tipo=tipo, direccion="recibido", canal="consultorio",
        )  # fmt: skip
    return {"id": documento, "paciente": datos["paciente"]}


def test_propuesta_requiere_aceptacion_de_la_asistente(asistente, admin, datos, ia_extraccion):
    doc = documento_limpio(admin, datos, ia_extraccion, "constancia_fiscal", CONSTANCIA)
    respuesta = asistente.post(f"/api/documentos/{doc['id']}/extraer")
    assert respuesta.status_code == 201, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["propuesta"]["rfc"] == "GODE561231GR8"
    assert cuerpo["propuesta"]["cp"] == "06600"
    # E5: nada se escribe en el perfil fiscal hasta que la asistente acepta.
    antes = uno(
        admin, "SELECT count(*) FROM perfiles_fiscales WHERE paciente_id = :p", p=doc["paciente"]
    )
    assert antes == 0
    resuelta = asistente.post(
        f"/api/extracciones/{cuerpo['solicitud_ia_id']}/resolver",
        json={
            "accion": "aceptar",
            "campos": {"uso_cfdi": "G03", "regimen": "605"},
        },
    )
    assert resuelta.status_code == 200, resuelta.text
    despues = uno(
        admin, "SELECT count(*) FROM perfiles_fiscales WHERE paciente_id = :p", p=doc["paciente"]
    )
    assert despues == 1


def test_propuesta_se_registra_en_bitacora(asistente, admin, datos, ia_extraccion):
    doc = documento_limpio(admin, datos, ia_extraccion, "poliza", POLIZA)
    respuesta = asistente.post(f"/api/documentos/{doc['id']}/extraer")
    assert respuesta.status_code == 201, respuesta.text
    solicitud = respuesta.json()["solicitud_ia_id"]
    assert solicitud is not None
    fila = uno(
        admin,
        "SELECT row_to_json(s) FROM solicitudes_ia s WHERE id = :i",
        i=solicitud,
    )
    assert fila["funcion"] == "extraccion_documento"
    assert fila["recurso_id"] == str(doc["id"])
    assert fila["estado_tecnico"] == "ok"
    assert fila["sugerencia"]["numero_poliza"] == "PRUEBA-0001"
    assert fila["resultado"] is None
    assert len(fila["entrada_sha256"]) == 64
    # E11: otra extracción del mismo documento deja la anterior descartada.
    segunda = asistente.post(f"/api/documentos/{doc['id']}/extraer").json()["solicitud_ia_id"]
    assert (
        uno(admin, "SELECT resultado FROM solicitudes_ia WHERE id = :i", i=solicitud)
        == "descartada"
    )
    assert uno(admin, "SELECT resultado FROM solicitudes_ia WHERE id = :i", i=segunda) is None

"""Extracción con IA de la constancia y la póliza (QRX-020; spec 002 E1–E11)."""

from app.services import extraccion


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

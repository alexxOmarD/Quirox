"""Extracción con IA de la constancia y la póliza (QRX-020; spec 002 E1–E11)."""

from app.services import extraccion


def test_rfc_con_formato_invalido_se_descarta():
    # Persona física (13), persona moral (12) y mayúsculas/espacios se aceptan con formato válido.
    assert extraccion.limpiar_rfc("GODE561231GR8") == "GODE561231GR8"
    assert extraccion.limpiar_rfc("PEÑA561231GR8") == "PEÑA561231GR8"
    assert extraccion.limpiar_rfc(" gode 561231 gr8 ") == "GODE561231GR8"
    # Largo, dígitos donde van letras y caracteres ajenos se descartan (E4).
    assert extraccion.limpiar_rfc("GODE56123GR8") is None
    assert extraccion.limpiar_rfc("1234561231GR8") is None
    assert extraccion.limpiar_rfc("GODE561231G!8") is None
    assert extraccion.limpiar_rfc("") is None
    assert extraccion.limpiar_rfc(None) is None

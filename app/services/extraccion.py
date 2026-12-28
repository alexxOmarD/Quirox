"""Extracción de datos de la constancia fiscal y la póliza (QRX-020; spec 002 E1–E11).

Lo que sale de aquí es una propuesta: nada se guarda hasta que la asistente la acepta (E5).
"""

import re
import unicodedata
from typing import Any

# Formato del RFC: persona moral (3 letras) o física (4), fecha AAMMDD, homoclave de 3.
# Tomado de la estructura pública del RFC; la regla exacta del SAT no se verificó aquí.
_RFC = re.compile(r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{2}[0-9A]")


def _normal(valor: str) -> str:
    """Mayúsculas y sin espacios ni guiones. La Ñ se conserva: el RFC la admite."""
    return re.sub(r"[\s-]", "", valor).upper()


def limpiar_rfc(valor: Any) -> str | None:
    """El RFC normalizado si cumple el formato; `None` para captura manual (E4)."""
    if not isinstance(valor, str):
        return None
    candidato = _normal(valor)
    if _RFC.fullmatch(candidato) is None:
        return None
    return candidato


# Parte del catálogo c_RegimenFiscal del SAT que usa el spike (spikes/documentos). El catálogo
# completo no se verificó aquí: [no verificado] hasta cotejarlo con el SAT.
REGIMENES = {
    "601": "General de Ley Personas Morales",
    "603": "Personas Morales con Fines no Lucrativos",
    "605": "Sueldos y Salarios e Ingresos Asimilados a Salarios",
    "606": "Arrendamiento",
    "612": "Personas Físicas con Actividades Empresariales y Profesionales",
    "616": "Sin obligaciones fiscales",
    "621": "Incorporación Fiscal",
    "626": "Régimen Simplificado de Confianza",
}


def _clave_regimen(nombre: str) -> str | None:
    buscado = _normal_texto(nombre)
    for clave, oficial in REGIMENES.items():
        if buscado == _normal_texto(oficial):
            return clave
    return None


def _normal_texto(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_acentos.upper().split())


def _campo(texto: str, etiqueta: str) -> str | None:
    """Valor de una línea «Etiqueta: valor». Si la etiqueta aparece varias veces, da la primera."""
    encontrado = re.search(rf"^\s*{etiqueta}\s*:\s*(.+?)\s*$", texto, re.MULTILINE | re.IGNORECASE)
    return encontrado.group(1) if encontrado else None


def extraer_constancia_de_texto(texto: str) -> dict[str, Any]:
    """Campos de la constancia leídos del texto del PDF (E1, primero el parser; E4 en cada campo)."""
    regimenes = []
    for nombre in re.findall(
        r"^\s*R[ée]gimen Fiscal\s*:\s*(.+?)\s*$", texto, re.MULTILINE | re.IGNORECASE
    ):
        clave = _clave_regimen(nombre)
        if clave and clave not in regimenes:
            regimenes.append(clave)
    cp = _campo(texto, r"C[óo]digo Postal")
    return {
        "rfc": limpiar_rfc(_campo(texto, "RFC")),
        "razon_social": _campo(texto, r"Nombre, denominaci[óo]n o raz[óo]n social"),
        "regimenes": regimenes,
        "cp": cp if cp and re.fullmatch(r"\d{5}", cp) else None,
    }


class LectorFake:
    """Stub: lector de texto de mentira. Sin lector real aún (decisión pendiente)."""

    def leer(self, archivo: bytes) -> str | None:
        return None

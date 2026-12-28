"""Extracción de datos de la constancia fiscal y la póliza (QRX-020; spec 002 E1–E11).

Lo que sale de aquí es una propuesta: nada se guarda hasta que la asistente la acepta (E5).
"""

import re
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

"""Trámites de aseguradora (QRX-021, spec 003 §Trámite de aseguradora). Stub inicial: solo firmas."""

TRANSICIONES: frozenset[tuple[str, str]] = frozenset()


def transicion_permitida(de: str, a: str) -> bool:
    return False


def repartir(total: int, autorizado: int, deducible: int, coaseguro: tuple, tope=None) -> dict:
    return {}


def checklist(modalidad: str, presentes: set[str]) -> list[str]:
    return []


def informe_html(datos: dict) -> str:
    return ""

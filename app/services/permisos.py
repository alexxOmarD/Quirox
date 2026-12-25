"""Matriz de permisos de `docs/specs/001-acceso/permisos.md`. Lo que no aparece se niega.

Un cambio empieza en ese archivo: `test_permisos_por_rol_siguen_la_matriz` compara los dos.
"""

import uuid
from typing import Literal

Accion = Literal["leer", "crear", "editar"]

_L: frozenset[str] = frozenset({"leer"})
_C: frozenset[str] = frozenset({"crear"})
_E: frozenset[str] = frozenset({"editar"})
_NADA: frozenset[str] = frozenset()
_TODO = _L | _C | _E

# recurso: (médico, asistente)
_MATRIZ = {
    "consultorio": (_L | _E, _L),
    "usuario_administrar": (_C | _E, _NADA),
    "usuario_lista": (_L, _L),
    "perfil_propio": (_L | _E, _L | _E),
    "solicitud": (_TODO, _TODO),
    "paciente": (_TODO, _TODO),
    "cita": (_TODO, _TODO),
    "consulta": (_TODO, _L),
    "consulta_firmar": (_C, _NADA),
    "consulta_adenda": (_C, _NADA),
    "receta": (_TODO, _L),
    "caso": (_TODO, _TODO),
    "tramite": (_L, _TODO),
    "documento": (_TODO, _TODO),
    "liga_documentos": (_C | _E, _C | _E),
    "factura": (_L, _TODO),
    "cargo_pago": (_L | _C, _TODO),
    "caja": (_L, _TODO),
    "nota_interna": (_TODO, _TODO),
    "bitacora": (_L, _NADA),
    "consentimiento": (_TODO, _TODO),
    "aviso_privacidad": (_L, _L),
}
PERMISOS = {r: {"medico": m, "asistente": a} for r, (m, a) in _MATRIZ.items()}

# Plan 001 §Contracts: lista cerrada de lo que se atiende sin sesión.
PUBLICOS = frozenset(
    {
        ("GET", "/api/health"),
        ("GET", "/api/ready"),
        ("POST", "/api/auth/login"),
        ("POST", "/api/invitaciones/aceptar"),
        ("GET", "/api/ligas/{token}"),
        ("POST", "/api/ligas/{token}/documentos"),
        ("POST", "/api/solicitudes"),
    }
)


def puede(rol: str, recurso: str, accion: str) -> bool:
    return accion in PERMISOS[recurso].get(rol, _NADA)


def puede_firmar(rol: str, usuario_id: uuid.UUID, autor_id: uuid.UUID) -> bool:
    """R2 y R5: solo un médico, y solo su propia nota."""
    return puede(rol, "consulta_firmar", "crear") and usuario_id == autor_id

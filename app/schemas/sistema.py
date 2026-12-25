"""Bitácora y propuestas de IA. Solo lectura: las escribe el servidor."""

from datetime import datetime
from typing import Literal

from app.schemas.base import Id, Salida


class BitacoraLeer(Salida):
    usuario_id: Id | None
    accion: str
    recurso_tipo: str | None
    recurso_id: Id | None
    datos: dict
    creada_en: datetime


class SolicitudIALeer(Salida):
    """Contiene datos de salud: solo para el médico (fila «Bitácora / SolicitudIA»)."""

    funcion: Literal["dictado_nota", "extraccion_documento"]
    usuario_id: Id
    recurso_tipo: str
    recurso_id: Id
    proveedor: str
    modelo: str
    version_instrucciones: str
    estado_tecnico: Literal["ok", "invalida", "fallo_proveedor"]
    transcripcion: str | None
    sugerencia: dict | None
    resultado: Literal["aceptada", "editada", "descartada"] | None
    resultado_por_campo: dict | None
    creada_en: datetime
    resuelta_en: datetime | None
    resuelta_por: Id | None
    cerrada_por_solicitud_id: Id | None

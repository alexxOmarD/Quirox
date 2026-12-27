"""Bitácora de auditoría y de sugerencias de IA (IDEA.md §6 y §9).

Solo se agrega: la base rechaza UPDATE y DELETE sobre `bitacora` y la API solo la lee. Por lo
mismo solo lleva ids: nunca correos, tokens, nombres ni texto clínico (`models/sistema.py`).

Ninguna función confirma: la línea queda en la transacción de la acción que describe, así que si
esa acción se revierte, la bitácora no afirma que ocurrió.
"""

import hashlib
import re
import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.models.expediente import SolicitudIA
from app.models.sistema import Bitacora
from app.services.auth import UsuarioSesion

Resultado = Literal["aceptada", "editada", "descartada"]
RESULTADOS = ("aceptada", "editada", "descartada")
# Un nombre fijo del código, nunca texto de una persona: `login.<correo>` no cabe aquí.
_NOMBRE = re.compile(r"[a-z_]+(\.[a-z_]+){0,2}")
_CLAVE = re.compile(r"[a-z_]{1,40}")


class NoEncontrada(Exception):
    """La sugerencia no existe en este consultorio."""


class YaResuelta(Exception):
    """Una persona ya aceptó, editó o descartó esta sugerencia."""


def _solo_ids(datos: dict) -> dict:
    """Los datos extra son ids, números o banderas. Un texto podría ser un dato de salud."""
    limpios: dict = {}
    for clave, valor in datos.items():
        if not _CLAVE.fullmatch(clave):
            raise TypeError("la bitácora solo guarda claves fijas en minúsculas")
        if isinstance(valor, uuid.UUID):
            limpios[clave] = str(valor)
        elif valor is None or isinstance(valor, bool | int):
            limpios[clave] = valor
        else:
            raise TypeError("la bitácora solo guarda ids, números o banderas")
    return limpios


def registrar(
    db: Session,
    quien: UsuarioSesion | None,
    que: str,
    recurso_tipo: str | None = None,
    recurso_id: uuid.UUID | None = None,
    *,
    consultorio_id: uuid.UUID | None = None,
    datos: dict | None = None,
) -> None:
    """Quién (`quien`, o nadie si lo hizo el sistema), qué (`que`) y sobre qué; el cuándo lo pone
    la base. Un `quien` sin consultorio explícito usa el suyo."""
    for nombre in (que, recurso_tipo):
        if nombre is not None and not (len(nombre) <= 64 and _NOMBRE.fullmatch(nombre)):
            raise ValueError("la acción y el recurso son nombres fijos, como «nota.firmada»")
    consultorio = quien.consultorio_id if quien else consultorio_id
    if consultorio is None:
        raise ValueError("falta el consultorio")
    db.add(
        Bitacora(
            consultorio_id=consultorio,
            usuario_id=quien.id if quien else None,
            accion=que,
            recurso_tipo=recurso_tipo,
            recurso_id=recurso_id,
            datos=_solo_ids(datos or {}),
        )
    )
    db.flush()


def registrar_ia(
    db: Session,
    quien: UsuarioSesion,
    funcion: Literal["dictado_nota", "extraccion_documento"],
    recurso_tipo: str,
    recurso_id: uuid.UUID,
    *,
    sugerencia: dict | None,
    proveedor: str,
    modelo: str,
    version_instrucciones: str,
    entrada: bytes,
    estado_tecnico: Literal["ok", "invalida", "fallo_proveedor"] = "ok",
    transcripcion: str | None = None,
) -> SolicitudIA:
    """Guarda lo que propuso la IA, aún sin resultado. La entrada se guarda como huella."""
    solicitud = SolicitudIA(
        consultorio_id=quien.consultorio_id,
        funcion=funcion,
        usuario_id=quien.id,
        recurso_tipo=recurso_tipo,
        recurso_id=recurso_id,
        proveedor=proveedor,
        modelo=modelo,
        version_instrucciones=version_instrucciones,
        estado_tecnico=estado_tecnico,
        entrada_sha256=hashlib.sha256(entrada).hexdigest(),
        transcripcion=transcripcion,
        sugerencia=sugerencia,
    )
    db.add(solicitud)
    db.flush()
    registrar(db, quien, "ia.sugerida", "solicitud_ia", solicitud.id, datos={})
    return solicitud


def resolver_ia(
    db: Session,
    quien: UsuarioSesion,
    solicitud_id: uuid.UUID,
    resultado: Resultado,
    por_campo: dict | None = None,
) -> SolicitudIA:
    """Anota lo que decidió la persona. Se decide una sola vez."""
    if resultado not in RESULTADOS:
        raise ValueError(f"resultado inválido: {resultado}")
    solicitud = db.scalars(
        select(SolicitudIA)
        .where(SolicitudIA.id == solicitud_id, SolicitudIA.consultorio_id == quien.consultorio_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if solicitud is None:
        raise NoEncontrada
    if solicitud.resultado is not None:
        raise YaResuelta
    solicitud.resultado = resultado
    solicitud.resultado_por_campo = por_campo
    solicitud.resuelta_en = func.now()
    solicitud.resuelta_por = quien.id
    db.flush()
    registrar(db, quien, f"ia.{resultado}", "solicitud_ia", solicitud.id)
    return solicitud


def listar(
    db: Session,
    consultorio_id: uuid.UUID,
    limite: int,
    antes: datetime | None = None,
    antes_id: uuid.UUID | None = None,
) -> list[Bitacora]:
    """Lo más reciente primero. El cursor es (`creada_en`, `id`) de la última línea vista."""
    consulta = select(Bitacora).where(Bitacora.consultorio_id == consultorio_id)
    if antes is not None:
        pivote = (antes, antes_id or uuid.UUID(int=2**128 - 1))
        consulta = consulta.where(tuple_(Bitacora.creada_en, Bitacora.id) < tuple_(*pivote))
    return list(
        db.scalars(consulta.order_by(Bitacora.creada_en.desc(), Bitacora.id.desc()).limit(limite))
    )

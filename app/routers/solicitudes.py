"""Formulario público de solicitudes: sin sesión, sin cookie (plan 001: lista pública cerrada)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, StringConstraints
from sqlalchemy import select

from app.deps import BaseDatos, ConsultorioActual, ip_cliente, requiere
from app.models.agenda import Solicitud
from app.schemas.base import Entrada, Salida
from app.services import solicitudes

router = APIRouter(prefix="/api/solicitudes", tags=["solicitudes"])

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Consentimiento(Entrada):
    atencion: bool
    ia_terceros: bool = False


class SolicitudCrear(Entrada):
    consultorio: Annotated[str, Field(min_length=1, max_length=100)]
    nombre: Annotated[Texto, Field(max_length=200)]
    telefono: Annotated[Texto, Field(max_length=40)]
    motivo: Annotated[Texto, Field(max_length=2000)]
    aseguradora: Annotated[str | None, Field(max_length=120)] = None
    consentimiento: Consentimiento
    # Señuelo anti-bots: está oculto en la página, así que una persona nunca lo llena.
    web: Annotated[str, Field(max_length=200)] = ""


class SolicitudCreada(Entrada):
    folio: str
    liga_whatsapp: str


@router.post("", status_code=201)
def crear(datos: SolicitudCrear, request: Request, db: BaseDatos) -> SolicitudCreada:
    if not datos.consentimiento.atencion:
        raise HTTPException(422, "revisa los datos y acepta el aviso de privacidad")
    if datos.web:
        # Señuelo lleno: es un bot. Se le responde como si hubiera funcionado y no se guarda nada.
        return SolicitudCreada(folio="SOL-000000", liga_whatsapp="https://wa.me/")
    r = solicitudes.crear(
        db,
        ip_cliente(request),
        datos.consultorio,
        datos.nombre,
        datos.telefono,
        datos.motivo,
        (datos.aseguradora or "").strip() or None,
        datos.consentimiento.ia_terceros,
    )
    if r.error == 429:
        raise HTTPException(
            429,
            "demasiados envíos; espera antes de volver a probar",
            headers={"Retry-After": str(r.reintentar_en)},
        )
    if r.error == 404:
        raise HTTPException(404, "consultorio no encontrado")
    if r.error:
        raise HTTPException(503, "este consultorio aún no puede recibir solicitudes")
    return SolicitudCreada(folio=r.folio, liga_whatsapp=r.liga_whatsapp)


class SolicitudLeer(Salida):
    folio: str
    nombre: str
    telefono: str
    motivo: str
    aseguradora: str | None
    estado: str
    creada_en: datetime


@router.get("", dependencies=[Depends(requiere("solicitud", "leer"))])
def listar(db: BaseDatos, consultorio: ConsultorioActual) -> list[SolicitudLeer]:
    """La bandeja de la asistente: lo más nuevo primero. Con la sesión, solo ve su consultorio."""
    filas = db.scalars(
        select(Solicitud)
        .where(Solicitud.consultorio_id == consultorio)
        .order_by(Solicitud.creada_en.desc(), Solicitud.folio.desc())
        .limit(200)
    ).all()
    return [SolicitudLeer.model_validate(f) for f in filas]

"""Catálogo de eventos de tiempo real (docs/contracts/eventos.md). Solo ids."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.base import Id


class Evento(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evento_id: Id


class SolicitudCreada(Evento):
    tipo: Literal["solicitud.creada"] = "solicitud.creada"
    solicitud_id: Id


class CitaCreada(Evento):
    tipo: Literal["cita.creada"] = "cita.creada"
    cita_id: Id
    paciente_id: Id


class CirugiaRegistrada(Evento):
    tipo: Literal["cirugia.registrada"] = "cirugia.registrada"
    caso_id: Id
    paciente_id: Id


class PendienteCreado(Evento):
    tipo: Literal["pendiente.creado"] = "pendiente.creado"
    pendiente_id: Id


class DocumentoRecibido(Evento):
    tipo: Literal["documento.recibido"] = "documento.recibido"
    documento_id: Id
    paciente_id: Id


class PagoRegistrado(Evento):
    tipo: Literal["pago.registrado"] = "pago.registrado"
    pago_id: Id
    paciente_id: Id
    es_reverso: bool


EVENTOS = (
    SolicitudCreada,
    CitaCreada,
    CirugiaRegistrada,
    PendienteCreado,
    DocumentoRecibido,
    PagoRegistrado,
)


class Aviso(BaseModel):
    """Lo único que viaja por `NOTIFY` y por el WebSocket antes de releer bajo RLS."""

    model_config = ConfigDict(extra="forbid")

    consultorio_id: Id
    evento_id: Id

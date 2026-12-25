"""Spec 002: consulta, receta, documentos, consentimiento y propuestas de IA."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.schemas.base import Entrada, Id, Salida, Texto

TipoDocumento = Literal[
    "poliza", "constancia_fiscal", "identificacion", "estudio", "consentimiento", "otro"
]
EstadoDocumento = Literal["por revisar", "confirmado", "rechazado"]
Finalidad = Literal["atencion", "ia_terceros"]


class SignosVitales(Entrada):
    """Rangos solo contra errores de captura, no son criterio clínico."""

    ta_sistolica: int | None = Field(default=None, ge=0, le=400)
    ta_diastolica: int | None = Field(default=None, ge=0, le=300)
    fc: int | None = Field(default=None, ge=0, le=400)
    fr: int | None = Field(default=None, ge=0, le=200)
    temperatura: Decimal | None = Field(default=None, ge=20, le=50, decimal_places=1)
    spo2: int | None = Field(default=None, ge=0, le=100)
    peso_kg: Decimal | None = Field(default=None, gt=0, le=500, decimal_places=2)
    talla_cm: Decimal | None = Field(default=None, gt=0, le=260, decimal_places=1)


class ConsultaCrear(Entrada):
    paciente_id: Id
    cita_id: Id | None = None
    signos_vitales: SignosVitales = SignosVitales()
    observaciones: Texto | None = None
    exploracion: Texto | None = None
    diagnosticos: list[Texto] = Field(default_factory=list)
    plan: Texto | None = None


class AdendaCrear(Entrada):
    texto: Texto


class AdendaLeer(Salida):
    consulta_id: Id
    autor_id: Id
    texto: str
    creada_en: datetime


class ConsultaLeer(ConsultaCrear, Salida):
    # Obligatorios al leer: si faltan es un error, no una nota que parece vacía.
    signos_vitales: SignosVitales
    adendas: list[AdendaLeer]
    medico_id: Id
    estado: Literal["borrador", "firmada", "descartada"]
    version: int
    imc: Decimal | None  # lo calcula el servidor
    firmada_en: datetime | None


class Medicamento(Entrada):
    generico: Texto
    presentacion: Texto
    dosis: Texto
    via: Texto
    frecuencia: Texto
    duracion: Texto


class RecetaCrear(Entrada):
    consulta_id: Id
    medicamentos: list[Medicamento] = Field(min_length=1, max_length=30)


class RecetaLeer(Salida):
    folio: str
    consulta_id: Id
    estado: Literal["emitida", "cancelada"]
    emitida_en: datetime
    medicamentos: list[Medicamento]


class DocumentoLeer(Salida):
    """La clave del almacenamiento nunca sale por la API."""

    paciente_id: Id
    tipo: TipoDocumento
    direccion: Literal["enviado", "recibido"]
    estado: EstadoDocumento
    canal: Literal["liga", "consultorio"]
    creado_en: datetime


class AvisoLeer(Entrada):
    version: int
    texto: str
    finalidades: list[dict]

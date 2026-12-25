"""Solicitudes, pacientes, citas, cirugías, notas internas y pendientes."""

from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.schemas.base import Entrada, Id, Salida, Texto
from app.schemas.cobros import PerfilFiscalLeer

EstadoSolicitud = Literal["nueva", "convertida", "descartada"]
EstadoCita = Literal["por_confirmar", "confirmada", "atendida", "cancelada"]
EstadoCaso = Literal["programado", "realizado", "cancelado"]
Origen = Literal["programada", "urgencia"]


class SolicitudCrear(Entrada):
    """Formulario público: sin sesión, con límites estrictos."""

    consultorio: str = Field(max_length=80, description="slug público")
    nombre: str = Field(min_length=1, max_length=120)
    telefono: str = Field(min_length=7, max_length=20)
    motivo: str = Field(min_length=1, max_length=500)
    tipo: str = Field(min_length=1, max_length=40)
    aseguradora: str | None = Field(default=None, max_length=80)
    aviso_version: int
    finalidades: list[str] = Field(max_length=10)


class SolicitudLeer(Salida):
    folio: str
    nombre: str
    telefono: str
    motivo: str
    tipo: str
    aseguradora: str | None
    estado: EstadoSolicitud
    paciente_id: Id | None
    creada_en: datetime


class PacienteCrear(Entrada):
    nombre: Texto
    nacimiento: date | None = None
    telefono: str | None = Field(default=None, max_length=20)
    alergias: list[Texto] = Field(default_factory=list)
    antecedentes: Texto | None = None


class PolizaCrear(Entrada):
    aseguradora: Texto
    numero: Texto
    vigencia_fin: date | None = None


class PolizaLeer(PolizaCrear, Salida):
    paciente_id: Id


class PacienteLeer(PacienteCrear, Salida):
    polizas: list[PolizaLeer]
    perfiles_fiscales: list[PerfilFiscalLeer]


class CitaCrear(Entrada):
    medico_id: Id
    sede_id: Id
    paciente_id: Id
    solicitud_id: Id | None = None
    inicio: AwareDatetime
    fin: AwareDatetime
    tipo: Texto

    @model_validator(mode="after")
    def intervalo(self):
        if self.fin <= self.inicio:
            raise ValueError("fin debe ser posterior a inicio")
        return self


class CitaLeer(Salida):
    medico_id: Id
    sede_id: Id
    paciente_id: Id
    solicitud_id: Id | None
    inicio: datetime
    fin: datetime
    tipo: str
    estado: EstadoCita


class CasoCrear(Entrada):
    paciente_id: Id
    procedimiento: Texto
    hospital: Texto | None = None
    fecha: AwareDatetime
    equipo: list[Texto] = Field(default_factory=list)
    origen: Origen


class CasoLeer(CasoCrear, Salida):
    medico_id: Id
    estado: EstadoCaso


class NotaInternaCrear(Entrada):
    texto: Texto
    menciones: list[Id] = Field(default_factory=list)
    recurso_tipo: str | None = None
    recurso_id: Id | None = None


class NotaInternaLeer(NotaInternaCrear, Salida):
    autor_id: Id
    creada_en: datetime


class PendienteLeer(Salida):
    asignado_a: Id | None
    paciente_id: Id | None
    caso_id: Id | None
    texto: str
    origen: str
    estado: Literal["abierto", "hecho", "cancelado"]

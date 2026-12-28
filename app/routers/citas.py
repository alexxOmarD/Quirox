"""Agenda: citas sin empalmes por médico (QRX-014)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, StringConstraints, model_validator

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, requiere
from app.routers.pacientes import aviso_duplicado
from app.schemas.base import Entrada, Salida
from app.services import citas

router = APIRouter(prefix="/api/citas", tags=["citas"])

Tipo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


DURACION_MAXIMA = timedelta(hours=12)
DESDE = datetime(2020, 1, 1, tzinfo=UTC)
HASTA = datetime(2100, 1, 1, tzinfo=UTC)


def _revisar_horas(inicio: datetime, fin: datetime) -> None:
    if fin <= inicio:
        raise ValueError("la cita debe terminar después de empezar")
    if fin - inicio > DURACION_MAXIMA:
        raise ValueError("una cita no dura más de 12 horas")
    if not DESDE <= inicio < HASTA:
        raise ValueError("la fecha de la cita está fuera de rango")


class CitaCrear(Entrada):
    medico_id: uuid.UUID
    sede_id: uuid.UUID
    inicio: AwareDatetime
    fin: AwareDatetime
    tipo: Tipo = "consulta"
    paciente_id: uuid.UUID | None = None
    solicitud_id: uuid.UUID | None = None
    confirmar_duplicado: bool = False

    @model_validator(mode="after")
    def _revisar(self):
        _revisar_horas(self.inicio, self.fin)
        if self.paciente_id is None and self.solicitud_id is None:
            raise ValueError("falta el paciente o la solicitud")
        return self


class CitaReprogramar(Entrada):
    inicio: AwareDatetime
    fin: AwareDatetime

    @model_validator(mode="after")
    def _revisar(self):
        _revisar_horas(self.inicio, self.fin)
        return self


class CitaLeer(Salida):
    medico_id: uuid.UUID
    sede_id: uuid.UUID
    paciente_id: uuid.UUID
    solicitud_id: uuid.UUID | None
    inicio: datetime
    fin: datetime
    tipo: str
    estado: str


class CitaAgenda(CitaLeer):
    paciente_nombre: str


class Opcion(Salida):
    nombre: str


class Opciones(Entrada):
    medicos: list[Opcion]
    sedes: list[Opcion]


def _responder(resultado: citas.Resultado) -> CitaLeer:
    if resultado.error:
        raise HTTPException(resultado.error, resultado.detalle)
    return CitaLeer.model_validate(resultado.cita)


@router.post("", status_code=201, dependencies=[Depends(requiere("cita", "crear"))])
def crear(datos: CitaCrear, db: BaseDatos, usuario: UsuarioActual):
    resultado = citas.crear(
        db, usuario, medico_id=datos.medico_id, sede_id=datos.sede_id, inicio=datos.inicio, fin=datos.fin,
        tipo=datos.tipo, paciente_id=datos.paciente_id, solicitud_id=datos.solicitud_id,
        confirmar_duplicado=datos.confirmar_duplicado,
    )  # fmt: skip
    if resultado.duplicados:
        return aviso_duplicado(resultado.duplicados)
    return _responder(resultado)


@router.get("", dependencies=[Depends(requiere("cita", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    desde: AwareDatetime,
    hasta: AwareDatetime,
    medico_id: uuid.UUID | None = None,
    sede_id: uuid.UUID | None = None,
) -> list[CitaAgenda]:
    if hasta <= desde or (hasta - desde).days > 62:
        raise HTTPException(422, "pide un rango de hasta dos meses")
    return [
        CitaAgenda(**CitaLeer.model_validate(c).model_dump(), paciente_nombre=nombre)
        for c, nombre in citas.listar(db, consultorio, desde, hasta, medico_id, sede_id)
    ]


@router.get("/opciones", dependencies=[Depends(requiere("cita", "leer"))])
def opciones(db: BaseDatos, consultorio: ConsultorioActual) -> Opciones:
    medicos, sedes = citas.opciones(db, consultorio)
    return Opciones(
        medicos=[Opcion(id=i, nombre=n) for i, n in medicos],
        sedes=[Opcion(id=i, nombre=n) for i, n in sedes],
    )


@router.post("/{cita_id}/confirmar", dependencies=[Depends(requiere("cita", "editar"))])
def confirmar(cita_id: uuid.UUID, db: BaseDatos, consultorio: ConsultorioActual) -> CitaLeer:
    return _responder(citas.cambiar_estado(db, consultorio, cita_id, "confirmada"))


@router.post("/{cita_id}/cancelar", dependencies=[Depends(requiere("cita", "editar"))])
def cancelar(cita_id: uuid.UUID, db: BaseDatos, consultorio: ConsultorioActual) -> CitaLeer:
    return _responder(citas.cambiar_estado(db, consultorio, cita_id, "cancelada"))


@router.patch("/{cita_id}", dependencies=[Depends(requiere("cita", "editar"))])
def reprogramar(
    cita_id: uuid.UUID, datos: CitaReprogramar, db: BaseDatos, consultorio: ConsultorioActual
) -> CitaLeer:
    return _responder(citas.reprogramar(db, consultorio, cita_id, datos.inicio, datos.fin))

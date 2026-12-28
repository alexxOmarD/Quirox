"""Cirugías y urgencias: registro desde el celular y lista para el calendario (QRX-018)."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, Field, StringConstraints, field_validator

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, requiere
from app.schemas.agenda import CasoCrear, CasoLeer
from app.schemas.base import Id
from app.services import cirugias

router = APIRouter(prefix="/api/cirugias", tags=["cirugias"])

DESDE = datetime(2020, 1, 1, tzinfo=UTC)
HASTA = datetime(2100, 1, 1, tzinfo=UTC)
RANGO_MAXIMO = timedelta(days=62)


def _corto(maximo: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=maximo)]


class CirugiaCrear(CasoCrear):
    procedimiento: _corto(200)
    hospital: _corto(120) | None = None
    equipo: list[_corto(120)] = Field(default_factory=list, max_length=20)
    aseguradora: _corto(80) | None = None
    # Solo lo manda la asistente, y solo hace falta si hay más de un médico.
    medico_id: Id | None = None

    @field_validator("fecha")
    @classmethod
    def _en_rango(cls, fecha: datetime) -> datetime:
        if not DESDE <= fecha < HASTA:
            raise ValueError("la fecha está fuera de rango")
        return fecha


class CirugiaLeer(CasoLeer):
    paciente_nombre: str


def _leer(caso, paciente: str) -> CirugiaLeer:
    return CirugiaLeer(**CasoLeer.model_validate(caso).model_dump(), paciente_nombre=paciente)


@router.post("", status_code=201, dependencies=[Depends(requiere("caso", "crear"))])
def registrar(datos: CirugiaCrear, db: BaseDatos, usuario: UsuarioActual) -> CirugiaLeer:
    try:
        caso, paciente = cirugias.registrar(
            db,
            usuario,
            datos.model_dump(exclude={"aseguradora", "medico_id"}),
            aseguradora=datos.aseguradora,
            medico_id=datos.medico_id,
        )
    except cirugias.NoEncontrado:
        raise HTTPException(404, "no encontrado") from None
    except cirugias.MedicoAjeno:
        raise HTTPException(403, "solo puedes registrar tus propias cirugías") from None
    except cirugias.MedicoSinElegir:
        raise HTTPException(422, "elige qué médico hará la cirugía") from None
    except cirugias.YaRegistrada:
        raise HTTPException(409, "esa cirugía ya está registrada") from None
    respuesta = _leer(caso, paciente)
    db.commit()
    return respuesta


@router.get("", dependencies=[Depends(requiere("caso", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    desde: AwareDatetime,
    hasta: AwareDatetime,
    medico_id: Id | None = None,
) -> list[CirugiaLeer]:
    if not timedelta(0) < hasta - desde <= RANGO_MAXIMO:
        raise HTTPException(422, "pide un rango de hasta dos meses")
    filas = cirugias.listar(db, consultorio, desde, hasta, medico_id)
    return [_leer(c, nombre) for c, nombre in filas]

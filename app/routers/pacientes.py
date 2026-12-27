"""Pacientes: alta, edición y búsqueda paginada (QRX-012)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import Field

from app.deps import BaseDatos, ConsultorioActual, del_consultorio, requiere
from app.models.agenda import Paciente
from app.schemas.agenda import PacienteCrear
from app.schemas.base import Entrada, Id, Salida, Texto
from app.services import pacientes

router = APIRouter(prefix="/api/pacientes", tags=["pacientes"])

MENSAJE_DUPLICADO = "ya hay una ficha con ese teléfono; confirma para crear otra"


class PacienteAlta(PacienteCrear):
    confirmar_duplicado: bool = False


class PacienteEditar(Entrada):
    """Solo cambia lo que se manda; `null` borra nacimiento, teléfono o antecedentes."""

    nombre: Texto | None = None
    nacimiento: date | None = None
    telefono: str | None = Field(default=None, max_length=20)
    alergias: list[Texto] | None = None
    antecedentes: Texto | None = None
    confirmar_duplicado: bool = False


class PacienteResumen(Salida):
    nombre: str
    nacimiento: date | None
    telefono: str | None
    alergias: list[str]
    antecedentes: str | None


class PaginaPacientes(Entrada):
    items: list[PacienteResumen]
    total: int


class Duplicado(Salida):
    nombre: str
    telefono: str | None


def aviso_duplicado(existentes: list[Paciente]) -> JSONResponse:
    cuerpo = {
        "detail": MENSAJE_DUPLICADO,
        "duplicados": [Duplicado.model_validate(p).model_dump(mode="json") for p in existentes],
    }
    return JSONResponse(cuerpo, status_code=409)


@router.get("", dependencies=[Depends(requiere("paciente", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    q: Annotated[str | None, Query(max_length=80)] = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 25,
    desplazar: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> PaginaPacientes:
    pagina = pacientes.buscar(db, consultorio, q, limite, desplazar)
    return PaginaPacientes(
        items=[PacienteResumen.model_validate(p) for p in pagina.items], total=pagina.total
    )


@router.post("", status_code=201, dependencies=[Depends(requiere("paciente", "crear"))])
def crear(datos: PacienteAlta, db: BaseDatos, consultorio: ConsultorioActual):
    campos = datos.model_dump(exclude={"confirmar_duplicado"})
    if not datos.confirmar_duplicado and (
        existentes := pacientes.duplicados(db, consultorio, datos.telefono)
    ):
        return aviso_duplicado(existentes)
    paciente = pacientes.crear(db, consultorio, campos)
    db.commit()
    return PacienteResumen.model_validate(paciente)


@router.get("/{paciente_id}", dependencies=[Depends(requiere("paciente", "leer"))])
def leer(paciente_id: Id, db: BaseDatos, consultorio: ConsultorioActual) -> PacienteResumen:
    return PacienteResumen.model_validate(del_consultorio(db, Paciente, paciente_id, consultorio))


@router.patch("/{paciente_id}", dependencies=[Depends(requiere("paciente", "editar"))])
def editar(
    paciente_id: uuid.UUID, datos: PacienteEditar, db: BaseDatos, consultorio: ConsultorioActual
):
    paciente = del_consultorio(db, Paciente, paciente_id, consultorio)
    cambios = datos.model_dump(exclude={"confirmar_duplicado"}, exclude_unset=True)
    if cambios.get("nombre", "") is None or cambios.get("alergias", []) is None:
        return JSONResponse({"detail": "nombre y alergias no pueden ser nulos"}, status_code=422)
    if (
        "telefono" in cambios
        and not datos.confirmar_duplicado
        and (existentes := pacientes.duplicados(db, consultorio, cambios["telefono"], paciente.id))
    ):
        return aviso_duplicado(existentes)
    pacientes.editar(paciente, cambios)
    db.commit()
    return PacienteResumen.model_validate(paciente)

"""Notas internas del consultorio (QRX-031). Permiso: fila «nota_interna» de la matriz (médico y
asistente). Los ids de los registros ligados se validan en el servicio, dentro del consultorio."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, requiere
from app.schemas.agenda import NotaInternaCrear, NotaInternaLeer
from app.schemas.base import Id
from app.services import bitacora, notas_internas

router = APIRouter(prefix="/api/notas-internas", tags=["notas_internas"])

RecursoTipo = Literal["paciente", "cita", "tramite"]


@router.get("", dependencies=[Depends(requiere("nota_interna", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    recurso_tipo: RecursoTipo | None = None,
    recurso_id: Id | None = None,
) -> list[NotaInternaLeer]:
    if (recurso_tipo is None) != (recurso_id is None):
        raise HTTPException(422, "recurso_tipo y recurso_id van juntos")
    try:
        notas = notas_internas.listar(db, consultorio, recurso_tipo, recurso_id)
    except notas_internas.RecursoInexistente:
        raise HTTPException(404, "no encontrado") from None
    return [NotaInternaLeer.model_validate(n) for n in notas]


@router.post("", status_code=201, dependencies=[Depends(requiere("nota_interna", "crear"))])
def crear(
    cuerpo: NotaInternaCrear,
    db: BaseDatos,
    consultorio: ConsultorioActual,
    usuario: UsuarioActual,
) -> NotaInternaLeer:
    try:
        nota = notas_internas.crear(db, consultorio, usuario.id, cuerpo)
    except notas_internas.RecursoInexistente:
        # Igual para lo ajeno y lo inexistente: no se crea nada, ni un pendiente para alguien de fuera.
        db.rollback()
        raise HTTPException(404, "no encontrado") from None
    except ValueError as error:
        db.rollback()
        raise HTTPException(422, str(error)) from None
    bitacora.registrar(db, usuario, "nota.creada", "nota_interna", nota.id)
    respuesta = NotaInternaLeer.model_validate(nota)
    db.commit()
    return respuesta

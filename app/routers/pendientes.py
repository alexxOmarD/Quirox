"""Pendientes del consultorio (QRX-018). Permiso: fila «NotaInterna / Pendiente» de la matriz."""

from fastapi import APIRouter, Depends, HTTPException

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, del_consultorio, requiere
from app.models.agenda import Pendiente
from app.schemas.agenda import PendienteLeer
from app.schemas.base import Id
from app.services import bitacora, pendientes

router = APIRouter(prefix="/api/pendientes", tags=["pendientes"])


class PendienteAbierto(PendienteLeer):
    paciente_nombre: str | None
    procedimiento: str | None


@router.get("", dependencies=[Depends(requiere("nota_interna", "leer"))])
def listar(db: BaseDatos, consultorio: ConsultorioActual) -> list[PendienteAbierto]:
    return [
        PendienteAbierto(
            **PendienteLeer.model_validate(p).model_dump(),
            paciente_nombre=paciente,
            procedimiento=procedimiento,
        )
        for p, paciente, procedimiento in pendientes.abiertos(db, consultorio)
    ]


@router.post("/{pendiente_id}/hecho", dependencies=[Depends(requiere("nota_interna", "editar"))])
def hecho(
    pendiente_id: Id, db: BaseDatos, consultorio: ConsultorioActual, usuario: UsuarioActual
) -> PendienteLeer:
    pendiente = del_consultorio(db, Pendiente, pendiente_id, consultorio)
    if pendiente.estado != "hecho":
        try:
            pendientes.marcar_hecho(pendiente)
        except pendientes.PendienteCancelado:
            raise HTTPException(409, "ese pendiente ya se canceló") from None
        bitacora.registrar(db, usuario, "pendiente.hecho", "pendiente", pendiente.id)
    respuesta = PendienteLeer.model_validate(pendiente)
    db.commit()
    return respuesta

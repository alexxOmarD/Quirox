"""Usuarios del consultorio: lista, desactivar y cambiar rol (spec 001 I6, R6)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.deps import BaseDatos, ConsultorioActual, requiere
from app.schemas.acceso import UsuarioLeer
from app.schemas.base import Entrada, Rol
from app.services import auth, usuarios

router = APIRouter(prefix="/api/usuarios", tags=["acceso"])

Administra = Annotated[auth.UsuarioSesion, Depends(requiere("usuario_administrar", "editar"))]
MENSAJES = {
    403: "tu rol no permite esta acción",
    404: "no encontrado",
    409: "el consultorio necesita al menos un médico activo, y nadie cambia su propio acceso",
}


class RolCambiar(Entrada):
    rol: Rol


def _responder(error: int | None) -> None:
    if error:
        raise HTTPException(error, MENSAJES[error])


@router.get("", dependencies=[Depends(requiere("usuario_lista", "leer"))])
def listar(db: BaseDatos, consultorio: ConsultorioActual) -> list[UsuarioLeer]:
    return [UsuarioLeer.model_validate(u) for u in usuarios.listar(db, consultorio)]


@router.post("/{id_}/desactivar", status_code=204)
def desactivar(id_: uuid.UUID, db: BaseDatos, quien: Administra) -> None:
    _responder(usuarios.desactivar(db, quien, id_))


@router.post("/{id_}/rol", status_code=204)
def cambiar_rol(id_: uuid.UUID, datos: RolCambiar, db: BaseDatos, quien: Administra) -> None:
    _responder(usuarios.cambiar_rol(db, quien, id_, datos.rol))

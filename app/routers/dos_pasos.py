"""Activación del segundo paso (spec 001, T1). El segundo paso del login va en `/api/auth/login`."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import StringConstraints

from app.deps import BaseDatos, SesionActual, UsuarioActual, ip_cliente, requiere
from app.routers.auth import rechazar
from app.schemas.base import Entrada
from app.services import dos_pasos

router = APIRouter(tags=["acceso"])

Codigo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class Confirmacion(Entrada):
    contrasena: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    codigo: Codigo


class ActivacionSalida(Entrada):
    clave: str
    uri: str
    matriz: list[list[bool]]


class RespaldoSalida(Entrada):
    respaldo: list[str]


@router.post("/api/2fa/iniciar", dependencies=[Depends(requiere("perfil_propio", "editar"))])
def iniciar(usuario: UsuarioActual, db: BaseDatos) -> ActivacionSalida:
    try:
        activacion = dos_pasos.iniciar_activacion(db, usuario)
    except dos_pasos.LlaveIncorrecta as error:
        raise HTTPException(503, "el segundo paso no está disponible") from error
    if activacion is None:
        raise HTTPException(409, "el segundo paso ya está activo")
    return ActivacionSalida(clave=activacion.clave, uri=activacion.uri, matriz=activacion.matriz)


@router.post("/api/2fa/activar", dependencies=[Depends(requiere("perfil_propio", "editar"))])
def activar(
    datos: Confirmacion, request: Request, sesion: SesionActual, db: BaseDatos
) -> RespaldoSalida:
    try:
        resultado, claros = dos_pasos.activar(
            db, sesion, datos.contrasena, datos.codigo, ip_cliente(request)
        )
    except dos_pasos.LlaveIncorrecta as error:
        raise HTTPException(503, "el segundo paso no está disponible") from error
    if resultado.error == 401:
        raise HTTPException(401, "código incorrecto")
    rechazar(resultado)
    return RespaldoSalida(respaldo=claros)

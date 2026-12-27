"""Invitar y aceptar una invitación (spec 001 I1–I8)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import Field, StringConstraints

from app.config import settings
from app.deps import BaseDatos, ip_cliente, requiere
from app.schemas.base import Entrada, Rol
from app.services import auth, invitaciones

router = APIRouter(prefix="/api/invitaciones", tags=["acceso"])

Correo = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s\x00@]+@[^\s\x00@]+$"),
]
Nombre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Token = Annotated[str, Field(min_length=1, max_length=200)]
Contrasena = Annotated[str, Field(min_length=1, max_length=1024)]


class InvitacionCrear(Entrada):
    correo: Correo
    rol: Rol


class InvitacionAceptar(Entrada):
    token: Token
    nombre: Nombre
    contrasena: Contrasena


@router.post("", status_code=201)
def invitar(
    datos: InvitacionCrear,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("usuario_administrar", "crear"))],
) -> dict[str, str]:
    """La liga se muestra una sola vez. Va en el fragmento (`#`) para que no viaje al servidor."""
    token = invitaciones.invitar(db, quien, datos.correo, datos.rol)
    return {"liga": f"{settings.origen_app}/#/invitacion/{token}"}


@router.post("/aceptar", status_code=201)
async def aceptar(datos: InvitacionAceptar, request: Request, db: BaseDatos) -> dict[str, str]:
    resultado = await run_in_threadpool(
        invitaciones.aceptar, db, datos.token, datos.nombre, datos.contrasena, ip_cliente(request)
    )
    if resultado.error == 429:
        raise HTTPException(
            429,
            "demasiados intentos; espera antes de volver a probar",
            headers={"Retry-After": str(resultado.reintentar_en)},
        )
    if resultado.error == 422:
        raise HTTPException(
            422, f"la contraseña necesita al menos {settings.contrasena_minima} caracteres"
        )
    if resultado.error:
        raise HTTPException(resultado.error, "la invitación no es válida")
    return {"estado": "creada"}

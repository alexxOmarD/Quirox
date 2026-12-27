"""Dependencias que usan todos los routers (spec 001).

Todo endpoint fuera de `permisos.PUBLICOS` declara `Depends(requiere(recurso, accion))`.
"""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models.base import DeConsultorio
from app.services import auth, dos_pasos, permisos

COOKIE = "__Host-quirox_sesion"

BaseDatos = Annotated[Session, Depends(get_db)]

# Un médico sin segundo paso solo puede activarlo, ver quién es y salir (spec 001, T1).
SIN_SEGUNDO_PASO = frozenset(
    {"/api/2fa/iniciar", "/api/2fa/activar", "/api/auth/yo", "/api/auth/logout"}
)


def origen_valido(origen: str | None) -> bool:
    """También la usa el WebSocket en el handshake. Sin origen configurado, nada pasa."""
    return bool(settings.origen_app) and origen == settings.origen_app


def ip_cliente(request: Request) -> str:
    return auth.ip_del_cliente(
        request.client.host if request.client else "",
        ",".join(request.headers.getlist("x-forwarded-for")),
        settings.saltos_proxy,
    )


def sesion_actual(request: Request, db: BaseDatos) -> auth.SesionVigente:
    sesion = auth.resolver_sesion(db, request.cookies.get(COOKIE))
    if sesion is None:
        raise HTTPException(401, "inicia sesión")
    if (
        settings.exigir_dos_pasos
        and sesion.usuario.rol == "medico"
        and request.url.path not in SIN_SEGUNDO_PASO
        and not dos_pasos.tiene_segundo_paso(db, sesion.usuario.id)
    ):
        raise HTTPException(403, "activa la verificación en dos pasos para continuar")  # T1
    return sesion


SesionActual = Annotated[auth.SesionVigente, Depends(sesion_actual)]


def usuario_actual(sesion: SesionActual) -> auth.UsuarioSesion:
    return sesion.usuario


UsuarioActual = Annotated[auth.UsuarioSesion, Depends(usuario_actual)]


def consultorio_actual(usuario: UsuarioActual) -> uuid.UUID:
    """El consultorio de la sesión, ya fijado en `db`."""
    return usuario.consultorio_id


ConsultorioActual = Annotated[uuid.UUID, Depends(consultorio_actual)]


class Requiere:
    def __init__(self, recurso: str, accion: permisos.Accion) -> None:
        if recurso not in permisos.PERMISOS or accion not in ("leer", "crear", "editar"):
            raise KeyError(f"permiso desconocido: {recurso}/{accion}")
        self.recurso, self.accion = recurso, accion

    def __call__(self, usuario: UsuarioActual) -> auth.UsuarioSesion:
        if not permisos.puede(usuario.rol, self.recurso, self.accion):
            raise HTTPException(403, "tu rol no permite esta acción")
        return usuario


def requiere(recurso: str, accion: permisos.Accion) -> Requiere:
    return Requiere(recurso, accion)


def permiso_declarado(ruta: APIRoute) -> tuple[str, str] | None:
    def buscar(nodo: Dependant) -> tuple[str, str] | None:
        if isinstance(nodo.call, Requiere):
            return nodo.call.recurso, nodo.call.accion
        return next((p for hijo in nodo.dependencies if (p := buscar(hijo))), None)

    return buscar(ruta.dependant)


def del_consultorio[M: DeConsultorio](
    db: Session, modelo: type[M], id_: uuid.UUID, consultorio_id: uuid.UUID
) -> M:
    """Registro propio, o 404 igual para lo ajeno y lo inexistente (C1)."""
    fila = db.scalar(
        select(modelo).where(modelo.id == id_, modelo.consultorio_id == consultorio_id)
    )
    if fila is None:
        raise HTTPException(404, "no encontrado")
    return fila


def exigir_autor(usuario: auth.UsuarioSesion, autor_id: uuid.UUID) -> None:
    if not permisos.puede_firmar(usuario.rol, usuario.id, autor_id):
        raise HTTPException(403, "solo quien escribió la nota puede firmarla")

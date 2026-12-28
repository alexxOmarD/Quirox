"""Suscribir y dar de baja los avisos de este navegador (QRX-027).

Cada quien administra solo los suyos: es la fila «su propio perfil» de la matriz.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import StringConstraints

from app.deps import BaseDatos, SesionActual, requiere
from app.schemas.base import Entrada
from app.services import push

router = APIRouter(prefix="/api/push", tags=["avisos"])

Direccion = Annotated[str, StringConstraints(min_length=1, max_length=2048)]
Llave = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Baja(Entrada):
    endpoint: Direccion


class Suscripcion(Baja):
    p256dh: Llave
    auth: Llave


class Estado(Entrada):
    """Sin llave pública, este servidor no envía avisos al teléfono."""

    llave_publica: str | None


@router.get("", dependencies=[Depends(requiere("perfil_propio", "leer"))])
def estado() -> Estado:
    return Estado(llave_publica=push.llave_publica())


@router.post(
    "/suscripcion", status_code=204, dependencies=[Depends(requiere("perfil_propio", "editar"))]
)
def suscribir(datos: Suscripcion, sesion: SesionActual, db: BaseDatos) -> None:
    if push.llave_publica() is None:
        raise HTTPException(503, "los avisos al teléfono no están disponibles")
    try:
        push.guardar(db, sesion, datos.endpoint, datos.p256dh, datos.auth)
    except push.DireccionDesconocida:
        raise HTTPException(422, "este navegador usa un servicio de avisos desconocido") from None
    except push.DeOtroConsultorio:
        raise HTTPException(409, "pide una suscripción nueva") from None


@router.post("/baja", status_code=204, dependencies=[Depends(requiere("perfil_propio", "editar"))])
def dar_de_baja(datos: Baja, sesion: SesionActual, db: BaseDatos) -> None:
    push.borrar(db, sesion, datos.endpoint)

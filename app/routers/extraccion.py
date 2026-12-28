"""Extracción de la constancia y la póliza (QRX-020; spec 002 E1–E11, P4).

La IA solo propone. Cada propuesta queda en `solicitudes_ia`; nada se escribe hasta que la
asistente la acepta (E5). Los permisos de destino se miran en el servicio (E10).
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from app.deps import BaseDatos, requiere
from app.routers.documentos import Almacen
from app.schemas.base import Entrada
from app.services import auth, extraccion
from app.services.extraccion import LectorDeTexto, ModeloDeVision, SinLector, SinVision

router = APIRouter(prefix="/api", tags=["extraccion"])


def lector_actual() -> LectorDeTexto:
    """Sin lector de PDF todavía: la captura manual cubre lo que no se lee (E8)."""
    return SinLector()


def vision_actual() -> ModeloDeVision | None:
    """`None` = IA apagada por entorno; igual que el dictado, sin proveedor elegido, falla."""
    from app.services.proveedores_ia import ia_global_encendida

    return SinVision() if ia_global_encendida() else None


Lector = Annotated[LectorDeTexto, Depends(lector_actual)]
Vision = Annotated[ModeloDeVision | None, Depends(vision_actual)]
Quien = Annotated[auth.UsuarioSesion, Depends(requiere("documento", "leer"))]


def _fallar(error: extraccion.Error) -> None:
    raise HTTPException(error.codigo, error.detalle)


class Extraido(Entrada):
    solicitud_ia_id: uuid.UUID
    propuesta: dict[str, Any]


class Resolucion(Entrada):
    accion: Literal["aceptar", "descartar"]
    campos: dict[str, Any] = Field(default_factory=dict)


@router.post("/documentos/{documento_id}/extraer", status_code=201)
def extraer(
    documento_id: uuid.UUID,
    db: BaseDatos,
    quien: Quien,
    almacen: Almacen,
    lector: Lector,
    vision: Vision,
) -> Extraido:
    try:
        resultado = extraccion.extraer(db, quien, documento_id, almacen, lector, vision)
    except extraccion.Error as error:
        _fallar(error)
    return Extraido(solicitud_ia_id=resultado.solicitud_id, propuesta=resultado.propuesta)


@router.post("/extracciones/{solicitud_id}/resolver")
def resolver(
    solicitud_id: uuid.UUID, datos: Resolucion, db: BaseDatos, quien: Quien
) -> dict[str, str]:
    try:
        extraccion.resolver(db, quien, solicitud_id, datos.accion, datos.campos)
    except extraccion.Error as error:
        _fallar(error)
    return {"estado": "resuelta"}

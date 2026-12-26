"""Leer la bitácora (solo el médico). No hay endpoint para editarla ni borrarla."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.deps import BaseDatos, ConsultorioActual, requiere
from app.schemas.sistema import BitacoraLeer
from app.services import bitacora

router = APIRouter(prefix="/api/bitacora", tags=["bitacora"])


@router.get("", dependencies=[Depends(requiere("bitacora", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
    antes: datetime | None = None,
    antes_id: uuid.UUID | None = None,
) -> list[BitacoraLeer]:
    filas = bitacora.listar(db, consultorio, limite, antes, antes_id)
    return [BitacoraLeer.model_validate(f) for f in filas]

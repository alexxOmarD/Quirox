"""WebSocket y sondeo de eventos (QRX-010, spec 001 plan §Contracts)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Engine

from app.db import get_engine
from app.deps import COOKIE, BaseDatos, ConsultorioActual, origen_valido, requiere
from app.services import tiempo_real

router = APIRouter(tags=["tiempo-real"])


# Tope de conexiones abiertas: cada WebSocket guarda una conexión de la base. Pasado el tope se
# cierra con 1013 y el cliente sigue por sondeo. Es por proceso: con varios procesos se multiplica.
MAX_POR_USUARIO = 3
MAX_TOTAL = 80  # bajo el max_connections (100) de PostgreSQL: caben la API y las migraciones
_abiertas: dict[uuid.UUID, int] = {}


@router.websocket("/api/ws")
async def tiempo_real_ws(
    websocket: WebSocket, engine: Annotated[Engine, Depends(get_engine)]
) -> None:
    # El middleware de `Origin` es HTTP y no ve el handshake del WebSocket: se exige aquí, y antes
    # de leer la cookie, para que otro sitio no pueda abrir la conexión con la sesión de la persona.
    if not origen_valido(websocket.headers.get("origin")):
        await websocket.close(tiempo_real.CIERRE_POLITICA)
        return
    token = websocket.cookies.get(COOKIE)
    sesion = await run_in_threadpool(tiempo_real.abrir_sesion, engine, token)
    if sesion is None or token is None:
        await websocket.close(tiempo_real.CIERRE_POLITICA)
        return
    await websocket.accept()
    usuario = sesion.usuario.id
    if _abiertas.get(usuario, 0) >= MAX_POR_USUARIO or sum(_abiertas.values()) >= MAX_TOTAL:
        await websocket.close(tiempo_real.CIERRE_SATURADO)
        return
    _abiertas[usuario] = _abiertas.get(usuario, 0) + 1
    try:
        await tiempo_real.servir(websocket, engine, token, sesion.usuario.consultorio_id)
    finally:
        _abiertas[usuario] -= 1
        if not _abiertas[usuario]:
            del _abiertas[usuario]


# Los eventos son solo ids del consultorio de la sesión: los ven los dos roles. No hay un recurso
# «evento» en la matriz de `permisos.md`; se usa el de cualquier persona con sesión (perfil propio).
@router.get("/api/eventos", dependencies=[Depends(requiere("perfil_propio", "leer"))])
def eventos(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    desde: Annotated[datetime | None, Query()] = None,
) -> dict:
    """Respaldo del WebSocket: el cliente repite la consulta con el `cursor` recibido cada 2 s."""
    lista, cursor = tiempo_real.eventos_desde(db, consultorio, desde)
    return {"eventos": lista, "cursor": cursor.isoformat()}

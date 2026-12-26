"""WebSocket y sondeo de eventos (QRX-010, spec 001 plan §Contracts)."""

from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Engine

from app.db import get_db, get_engine
from app.deps import COOKIE, BaseDatos, ConsultorioActual, origen_valido, requiere
from app.services import auth, tiempo_real

router = APIRouter(tags=["tiempo-real"])


def _abrir_sesion(engine: Engine, token: str | None) -> auth.SesionVigente | None:
    """Resuelve la cookie con la misma revisión de `get_db`; sin sesión o con base insegura, nada."""
    try:
        with contextmanager(get_db)(engine) as db:
            return auth.resolver_sesion(db, token)
    except HTTPException:
        return None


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
    sesion = await run_in_threadpool(_abrir_sesion, engine, token)
    if sesion is None or token is None:
        await websocket.close(tiempo_real.CIERRE_POLITICA)
        return
    await websocket.accept()
    await tiempo_real.servir(websocket, engine, token, sesion.usuario.consultorio_id)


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

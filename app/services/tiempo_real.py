"""Eventos de tiempo real (QRX-010, `docs/contracts/eventos.md`).

Quien produce un evento llama `publicar` dentro de la misma transacción que el cambio. El `NOTIFY`
sale al confirmar (si se revierte, no sale nada) y lleva solo `{consultorio_id, evento_id}`:
`LISTEN/NOTIFY` no respeta RLS, y cualquier cuenta de la base puede notificar cualquier canal,
así que el aviso se trata como no confiable y el contenido se relee bajo RLS antes de enviarlo.

Cada WebSocket abre su propia conexión de `LISTEN` (una por cliente conectado): es lo más simple
y funciona con varios procesos, a cambio de una conexión de la base por pestaña abierta.
"""

import asyncio
import json
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import psycopg
from fastapi import HTTPException, WebSocket
from fastapi.concurrency import run_in_threadpool
from psycopg.conninfo import make_conninfo
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.config import settings
from app.db import fijar_consultorio, get_db
from app.models.sistema import Evento
from app.services import auth, dos_pasos

logger = logging.getLogger("quirox")

CANAL = "quirox_eventos"
# Cada cuánto se comprueba que la sesión sigue vigente (el plan 001 pide cerrar si se revoca).
REVALIDAR_S = 30.0
# El sondeo repite lo reciente: `creado_en` es la hora de INICIO de la transacción, así que una
# transacción larga puede confirmarse después de otra más nueva. El cliente descarta repetidos.
TRASLAPE = timedelta(seconds=10)
PAGINA = 200
CIERRE_POLITICA = 1008
CIERRE_SATURADO = 1013
RESERVADAS = frozenset({"evento_id", "tipo"})


def publicar(db: Session, tipo: str, datos: dict) -> dict:
    """Guarda el evento y avisa al confirmar. No confirma: lo hace quien llama.

    `datos` lleva solo ids y banderas (nunca nombres, montos ni texto clínico). Devuelve el evento
    tal como lo reciben los clientes: `{evento_id, tipo, **datos}`.
    """
    if RESERVADAS & datos.keys():
        raise ValueError(f"datos no puede llevar {sorted(RESERVADAS & datos.keys())}")
    consultorio_id = db.info.get("consultorio_id")
    if consultorio_id is None:
        raise RuntimeError(
            "publicar necesita el consultorio fijado en la sesión (fijar_consultorio)"
        )
    evento = Evento(id=uuid.uuid4(), consultorio_id=consultorio_id, tipo=tipo, datos=datos)
    db.add(evento)
    db.flush()
    aviso = json.dumps({"consultorio_id": str(consultorio_id), "evento_id": str(evento.id)})
    db.execute(text("SELECT pg_notify(:canal, :aviso)"), {"canal": CANAL, "aviso": aviso})
    return como_mensaje(evento)


def como_mensaje(evento: Evento) -> dict:
    """Lo que ve el cliente: un objeto plano con el `tipo` y los ids del catálogo."""
    return {**evento.datos, "evento_id": str(evento.id), "tipo": evento.tipo}


@contextmanager
def sesion_corta(engine: Engine, consultorio_id: uuid.UUID) -> Iterator[Session]:
    """Sesión de base de un solo uso, con la misma revisión de `get_db` y el consultorio fijado."""
    with contextmanager(get_db)(engine) as db:
        fijar_consultorio(db, consultorio_id)
        yield db


def _falta_segundo_paso(db: Session, usuario_id: uuid.UUID, rol: str) -> bool:
    """Spec 001, T1: la misma regla que `deps.sesion_actual`, que el WebSocket no usa.

    Necesita el consultorio ya fijado en `db`."""
    return (
        settings.exigir_dos_pasos
        and rol == "medico"
        and not dos_pasos.tiene_segundo_paso(db, usuario_id)
    )


def sesion_vigente(engine: Engine, token: str, consultorio_id: uuid.UUID) -> bool:
    """¿Sigue vigente? No usa `resolver_sesion`: ese alarga `usada_en`, y una pestaña abierta
    mantendría la sesión viva para siempre, anulando la expiración por inactividad."""
    try:
        with sesion_corta(engine, consultorio_id) as db:
            fila = db.execute(
                text("SELECT * FROM auth_sesion(:t, :i)"),
                {
                    "t": auth.hash_token(token),
                    "i": timedelta(hours=settings.sesion_inactividad_h),
                },
            ).first()
            permitida = fila is not None and not _falta_segundo_paso(db, fila.usuario_id, fila.rol)
            db.rollback()
    except HTTPException:
        return False
    except SQLAlchemyError as error:
        logger.warning("no se pudo revalidar la sesión del tiempo real: %s", type(error).__name__)
        return False  # ante la duda se cierra: el cliente vuelve a entrar o sondea
    return permitida


def abrir_sesion(engine: Engine, token: str | None) -> auth.SesionVigente | None:
    """Sesión del handshake. Como `sesion_vigente`, no alarga `usada_en`: abrir o reabrir el
    WebSocket no cuenta como actividad de la persona."""
    if not token:
        return None
    try:
        with contextmanager(get_db)(engine) as db:
            fila = db.execute(
                text("SELECT * FROM auth_sesion(:t, :i)"),
                {"t": auth.hash_token(token), "i": timedelta(hours=settings.sesion_inactividad_h)},
            ).first()
            if fila is None:
                return None
            fijar_consultorio(db, fila.consultorio_id)
            falta = _falta_segundo_paso(db, fila.usuario_id, fila.rol)
            db.rollback()
    except (HTTPException, SQLAlchemyError):
        return None
    if falta:
        return None
    usuario = auth.UsuarioSesion(fila.usuario_id, fila.nombre, fila.rol, fila.consultorio_id)
    return auth.SesionVigente(fila.id, usuario)


def leer_evento(engine: Engine, consultorio_id: uuid.UUID, evento_id: uuid.UUID) -> dict | None:
    """Relee el evento bajo RLS con el contexto del suscriptor; vacío si no es de su consultorio."""
    with sesion_corta(engine, consultorio_id) as db:
        evento = db.scalar(
            select(Evento).where(Evento.id == evento_id, Evento.consultorio_id == consultorio_id)
        )
        mensaje = como_mensaje(evento) if evento else None
        db.rollback()
    return mensaje


def eventos_desde(
    db: Session, consultorio_id: uuid.UUID, desde: datetime | None
) -> tuple[list[dict], datetime]:
    """Eventos del consultorio desde el cursor (con traslape) y el cursor para la siguiente vez.

    Sin cursor no hay historia: solo se entrega la hora de la base para empezar desde ahí.
    """
    if desde is None:
        return [], db.scalar(select(text("clock_timestamp()")))
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=UTC)
    filas = db.scalars(
        select(Evento)
        .where(Evento.consultorio_id == consultorio_id, Evento.creado_en > desde - TRASLAPE)
        .order_by(Evento.creado_en, Evento.id)
        .limit(PAGINA)
    ).all()
    cursor = max((f.creado_en for f in filas), default=desde)
    return [como_mensaje(f) for f in filas], max(cursor, desde)


def _conexion(engine: Engine) -> str:
    url = engine.url
    return make_conninfo(
        host=url.host, port=url.port, dbname=url.database, user=url.username,
        password=url.password, connect_timeout=3,
        **{k: v for k, v in url.query.items() if isinstance(v, str)},
    )  # fmt: skip


async def servir(
    websocket: WebSocket, engine: Engine, token: str, consultorio_id: uuid.UUID
) -> None:
    """Entrega al cliente los eventos de su consultorio hasta que se cierre o la sesión caduque."""
    try:
        conexion = await psycopg.AsyncConnection.connect(_conexion(engine), autocommit=True)
    except psycopg.Error:
        logger.warning("no se pudo abrir LISTEN para el tiempo real")
        await websocket.close(1011)
        return
    async with conexion:
        await conexion.execute(f"LISTEN {CANAL}")
        await websocket.send_json({"tipo": "conectado"})
        cierre = asyncio.create_task(_esperar_cierre(websocket))
        entrega = asyncio.create_task(_entregar(websocket, conexion, engine, token, consultorio_id))
        try:
            await asyncio.wait({cierre, entrega}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for tarea in (cierre, entrega):
                tarea.cancel()
            await asyncio.wait(
                {cierre, entrega}
            )  # sin propagar la cancelación que acabamos de pedir


async def _esperar_cierre(websocket: WebSocket) -> None:
    """El cliente no manda nada: se lee para enterarse de que se fue y se corta si escribe."""
    try:
        await websocket.receive_text()
    except WebSocketDisconnect:
        return
    await websocket.close(CIERRE_POLITICA)


async def _entregar(
    websocket: WebSocket,
    conexion: psycopg.AsyncConnection,
    engine: Engine,
    token: str,
    consultorio_id: uuid.UUID,
) -> None:
    while True:
        # `notifies(timeout)` termina solo cuando se cumple el plazo: no se corta el lote a medias,
        # porque lo que quedara sin enviar nada lo recupera mientras el socket siga vivo.
        async for aviso in conexion.notifies(timeout=REVALIDAR_S):
            evento = await _de_este_consultorio(engine, consultorio_id, aviso.payload)
            if evento is not None:
                await websocket.send_json(evento)
        if not await run_in_threadpool(sesion_vigente, engine, token, consultorio_id):
            await websocket.close(CIERRE_POLITICA)
            return


async def _de_este_consultorio(
    engine: Engine, consultorio_id: uuid.UUID, payload: str
) -> dict | None:
    """El aviso no es confiable: se descarta lo ajeno o mal formado y se relee bajo RLS."""
    try:
        aviso = json.loads(payload)
        if uuid.UUID(aviso["consultorio_id"]) != consultorio_id:
            return None
        evento_id = uuid.UUID(aviso["evento_id"])
    except (ValueError, KeyError, TypeError):
        return None
    return await run_in_threadpool(leer_evento, engine, consultorio_id, evento_id)

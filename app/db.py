import uuid
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, SessionTransaction

from app.config import settings


class Base(DeclarativeBase):
    """Base de todos los modelos; Alembic lee `Base.metadata`."""


@lru_cache
def get_engine() -> Engine:
    """Conexión de la aplicación. Sin `APP_DATABASE_URL` usa la del dueño y `/api/ready` da 503."""
    return create_engine(
        settings.app_database_url or settings.database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


class SesionApp(Session):
    """Fija el consultorio al inicio de cada transacción (ADR 0003)."""


_FIJAR = text("SELECT set_config('app.consultorio_id', :consultorio, true)")


@event.listens_for(SesionApp, "after_begin")
def _fijar_al_empezar(db: Session, _: SessionTransaction, conexion: Connection) -> None:
    if consultorio := db.info.get("consultorio_id"):
        conexion.execute(_FIJAR, {"consultorio": str(consultorio)})


def fijar_consultorio(db: Session, consultorio_id: uuid.UUID) -> None:
    """Desde aquí, y en las transacciones que sigan, la base solo muestra ese consultorio."""
    db.info["consultorio_id"] = consultorio_id
    db.execute(_FIJAR, {"consultorio": str(consultorio_id)})


def get_db(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    with SesionApp(engine, expire_on_commit=False) as db:
        yield db


# ADR 0003: con cualquiera de estas ventajas, RLS deja de proteger. Se revisa también
# `session_user`, porque un `SET ROLE` se deshace con `RESET ROLE`.
_EVADE_RLS = text(
    """
    SELECT bool_or(
        r.rolsuper OR r.rolbypassrls
        OR pg_has_role(r.oid, 'quirox_auth', 'MEMBER')
        OR pg_has_role(r.oid, 'quirox_owner', 'MEMBER')
        OR has_schema_privilege(r.oid, 'public', 'CREATE')
        OR EXISTS (
            SELECT 1 FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
              AND pg_has_role(r.oid, c.relowner, 'MEMBER')
        )
    )
    FROM pg_roles r WHERE r.rolname IN (session_user, current_user)
    """
)


def rol_evade_rls(conexion: Connection) -> bool:
    return conexion.scalar(_EVADE_RLS) is not False

"""Piezas comunes: id, consultorio y llaves foráneas compuestas (ADR 0003)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Base.metadata.naming_convention = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_1_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}
Base.registry.update_type_annotation_map(
    {
        str: Text,
        uuid.UUID: Uuid,
        datetime: DateTime(timezone=True),
        date: Date,
        Decimal: Numeric,
    }
)

# Dinero: siempre entero en centavos.
Centavos = BigInteger


class Modelo(Base):
    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


class DeConsultorio(Modelo):
    """Toda tabla de negocio. La política RLS compara `consultorio_id`."""

    __abstract__ = True

    consultorio_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("consultorios.id"))


def tabla(*extra) -> tuple:
    """`__table_args__`: (consultorio_id, id) es único para poder referenciarlo."""
    return (UniqueConstraint("consultorio_id", "id"), *extra)


def fk(columna: str, destino: str) -> ForeignKeyConstraint:
    """Referencia dentro del mismo consultorio (las llaves foráneas no pasan por RLS)."""
    return ForeignKeyConstraint(
        ["consultorio_id", columna], [f"{destino}.consultorio_id", f"{destino}.id"]
    )


def valores(columna: str, *opciones: str) -> CheckConstraint:
    lista = ", ".join(f"'{o}'" for o in opciones)
    return CheckConstraint(f"{columna} IN ({lista})", name=columna)


def check(nombre: str, sql: str) -> CheckConstraint:
    return CheckConstraint(sql, name=nombre)


def ahora() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())

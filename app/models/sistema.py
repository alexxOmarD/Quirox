"""Folios, bitácora y eventos de tiempo real."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import DeConsultorio, ahora, fk, tabla


class Contador(DeConsultorio):
    """Folios consecutivos por consultorio (solicitudes, recetas)."""

    __tablename__ = "contadores"
    __table_args__ = tabla(UniqueConstraint("consultorio_id", "nombre"))

    nombre: Mapped[str]
    valor: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))


class Bitacora(DeConsultorio):
    """Solo agregar. Solo ids: nada de correos, tokens ni texto clínico."""

    __tablename__ = "bitacora"
    __table_args__ = tabla(fk("usuario_id", "usuarios"))

    usuario_id: Mapped[uuid.UUID | None]
    accion: Mapped[str]
    recurso_tipo: Mapped[str | None]
    recurso_id: Mapped[uuid.UUID | None]
    datos: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'"))
    creada_en: Mapped[datetime] = ahora()


class Evento(DeConsultorio):
    """El NOTIFY lleva solo {consultorio_id, evento_id}; el payload se relee aquí bajo RLS."""

    __tablename__ = "eventos"
    __table_args__ = tabla()

    tipo: Mapped[str]
    datos: Mapped[dict] = mapped_column(JSONB)
    creado_en: Mapped[datetime] = ahora()

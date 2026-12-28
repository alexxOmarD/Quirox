"""Suscripciones para avisar al teléfono (QRX-027). Ninguna guarda datos de pacientes."""

import uuid
from datetime import datetime

from sqlalchemy import Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import DeConsultorio, ahora, fk, tabla


class SuscripcionPush(DeConsultorio):
    """Un navegador que acepta avisos. Quien tenga `endpoint` y las llaves puede escribirle.

    Vive lo que su sesión: un trigger de la migración 0006 la borra cuando `revocada_en` se llena
    (salir, desactivar, cambiar la contraseña o cerrar sesiones a mano).
    """

    __tablename__ = "suscripciones_push"
    __table_args__ = tabla(
        fk("usuario_id", "usuarios"),
        fk("sesion_id", "sesiones"),
        Index("ix_suscripciones_push_consultorio_id_usuario_id", "consultorio_id", "usuario_id"),
        Index("ix_suscripciones_push_sesion_id", "sesion_id"),
    )

    usuario_id: Mapped[uuid.UUID]
    sesion_id: Mapped[uuid.UUID]
    # Único en todo el sistema: un aparato avisa a una sola persona.
    endpoint: Mapped[str] = mapped_column(unique=True)
    p256dh: Mapped[str]
    auth: Mapped[str]
    creada_en: Mapped[datetime] = ahora()

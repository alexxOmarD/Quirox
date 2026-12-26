"""Spec 001: consultorios, usuarios, sesiones, invitaciones y ligas."""

import uuid
from datetime import datetime

from sqlalchemy import Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import DeConsultorio, Modelo, ahora, check, fk, tabla, valores

ROLES = ("medico", "asistente")


class Consultorio(Modelo):
    __tablename__ = "consultorios"

    nombre: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    domicilio: Mapped[str | None]
    ia_habilitada: Mapped[bool] = mapped_column(server_default=text("false"))
    creado_en: Mapped[datetime] = ahora()


class Usuario(DeConsultorio):
    __tablename__ = "usuarios"
    __table_args__ = tabla(
        valores("rol", *ROLES), check("correo_minusculas", "correo = lower(correo)")
    )

    correo: Mapped[str] = mapped_column(unique=True)
    nombre: Mapped[str]
    contrasena_hash: Mapped[str]
    rol: Mapped[str]
    activo: Mapped[bool] = mapped_column(server_default=text("true"))
    cedula: Mapped[str | None]
    institucion_titulo: Mapped[str | None]
    creado_en: Mapped[datetime] = ahora()


class Sesion(DeConsultorio):
    __tablename__ = "sesiones"
    __table_args__ = tabla(fk("usuario_id", "usuarios"))

    usuario_id: Mapped[uuid.UUID]
    token_hash: Mapped[str] = mapped_column(unique=True)
    creada_en: Mapped[datetime] = ahora()
    usada_en: Mapped[datetime] = ahora()
    expira_en: Mapped[datetime]
    revocada_en: Mapped[datetime | None]


class Invitacion(DeConsultorio):
    __tablename__ = "invitaciones"
    __table_args__ = tabla(fk("creada_por", "usuarios"), valores("rol", *ROLES))

    creada_por: Mapped[uuid.UUID]
    correo: Mapped[str]
    rol: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    creada_en: Mapped[datetime] = ahora()
    expira_en: Mapped[datetime]
    usada_en: Mapped[datetime | None]
    revocada_en: Mapped[datetime | None]


class LigaDocumentos(DeConsultorio):
    __tablename__ = "ligas_documentos"
    __table_args__ = tabla(fk("paciente_id", "pacientes"), fk("creada_por", "usuarios"))

    paciente_id: Mapped[uuid.UUID]
    creada_por: Mapped[uuid.UUID]
    token_hash: Mapped[str] = mapped_column(unique=True)
    creado_en: Mapped[datetime] = ahora()
    expira_en: Mapped[datetime]
    revocada_en: Mapped[datetime | None]
    archivos_recibidos: Mapped[int] = mapped_column(server_default=text("0"))


class IntentoLogin(Modelo):
    """Única tabla sin RLS: ocurre antes de saber el consultorio."""

    __tablename__ = "intentos_login"
    __table_args__ = (
        Index(None, "correo_hash", "creado_en"),
        Index(None, "ip", "creado_en"),
        Index(None, "creado_en"),  # para borrar los viejos
    )

    correo_hash: Mapped[str]
    ip: Mapped[str]
    creado_en: Mapped[datetime] = ahora()

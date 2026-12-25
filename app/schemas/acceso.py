"""Spec 001: usuarios y consultorio. Los de sesión e invitación los define QRX-009."""

from datetime import datetime

from app.schemas.base import Entrada, Id, Rol, Salida


class ConsultorioLeer(Salida):
    nombre: str
    slug: str
    ia_habilitada: bool


class UsuarioLeer(Salida):
    """Nunca incluye el hash de la contraseña."""

    nombre: str
    correo: str
    rol: Rol
    activo: bool
    cedula: str | None
    institucion_titulo: str | None


class LigaCrear(Entrada):
    paciente_id: Id


class LigaLeer(Salida):
    """Nunca incluye el token ni su hash."""

    paciente_id: Id
    creada_por: Id
    creado_en: datetime
    expira_en: datetime
    revocada_en: datetime | None
    archivos_recibidos: int


class LigaCreada(LigaLeer):
    """Respuesta al crearla: la única vez que la liga completa sale del servidor."""

    url: str

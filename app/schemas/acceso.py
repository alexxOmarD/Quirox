"""Spec 001: usuarios y consultorio. Los de sesión e invitación los define QRX-009."""

from app.schemas.base import Rol, Salida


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

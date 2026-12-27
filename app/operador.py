"""Comandos del operador: `uv run python -m app.operador alta | contrasena`.

Todo se pregunta en la terminal. La contraseña nunca se recibe por argumento, porque quedaría en
el historial y en la lista de procesos. Guía: `docs/operador.md`.
"""

import argparse
import logging
import re
import sys
import uuid
import warnings
from collections.abc import Callable
from getpass import GetPassWarning, getpass
from typing import NoReturn

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import Engine, create_engine, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.config import settings
from app.db import SesionApp, fijar_consultorio, get_engine, rol_evade_rls
from app.models.acceso import Consultorio, Usuario
from app.routers.auth import Contrasena, Correo
from app.services import auth


class ErrorOperador(Exception):
    """Mensaje para quien opera; no se cambió nada."""


class Cancelado(Exception):
    """Ctrl+C o fin de la entrada en una pregunta, cuando todavía no se guarda nada."""


class Argumentos(argparse.ArgumentParser):
    """No repite lo que se escribió: podría ser una contraseña o una URL."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(
            2,
            "Argumentos no válidos. Las contraseñas no se pasan aquí: si escribiste una, ya quedó"
            " en el historial de la terminal; usa otra.\n",
        )


def motor_dueno() -> Engine:
    """Cuenta dueña de las tablas: la única que puede crear consultorios (ADR 0003)."""
    return create_engine(
        settings.database_url, connect_args={"connect_timeout": 3}, hide_parameters=True
    )


# --- Entradas -----------------------------------------------------------------------------------


def preguntar(pregunta: str, leer: Callable[[str], str] | None = None) -> str:
    try:
        return (leer or input)(pregunta)
    except (KeyboardInterrupt, EOFError):
        raise Cancelado from None


def _visible(valor: str) -> str:
    """Sin caracteres de control ni de dirección: podrían disfrazar lo que muestra la terminal."""
    return "".join(c if c.isprintable() else "?" for c in valor)


def _obligatorio(valor: str, que: str) -> str:
    if not (limpio := valor.strip()):
        raise ErrorOperador(f"falta {que}")
    return limpio


def _correo(valor: str) -> str:
    """La misma regla que el login: si no la cumple, esa persona nunca podría entrar."""
    try:
        return auth.normalizar_correo(TypeAdapter(Correo).validate_python(valor))
    except ValidationError:
        raise ErrorOperador("el correo no es válido") from None


def _slug(valor: str) -> str:
    slug = valor.strip()
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise ErrorOperador("el identificador solo lleva minúsculas sin acento, números y guiones")
    return slug


def _pedir_contrasena() -> str:
    with warnings.catch_warnings():
        # Sin terminal, `getpass` avisa y muestra lo que se escribe: mejor no seguir.
        warnings.simplefilter("error", GetPassWarning)
        try:
            contrasena = preguntar("Contraseña nueva: ", getpass)
            repetida = preguntar("Repite la contraseña: ", getpass)
        except GetPassWarning:
            raise ErrorOperador("hace falta una terminal para ocultar la contraseña") from None
    if contrasena != repetida:
        raise ErrorOperador("las contraseñas no coinciden")
    if not auth.contrasena_valida(contrasena):
        raise ErrorOperador(
            f"la contraseña necesita al menos {settings.contrasena_minima} caracteres"
        )
    try:
        return TypeAdapter(Contrasena).validate_python(contrasena)
    except ValidationError:
        raise ErrorOperador("la contraseña no puede pasar de 1024 caracteres") from None


# --- Comandos -----------------------------------------------------------------------------------


def alta() -> str:
    nombre = _obligatorio(preguntar("Nombre del consultorio: "), "el nombre del consultorio")
    slug = _slug(preguntar("Identificador para su página (ej. dra-lopez): "))
    medico = _obligatorio(preguntar("Nombre del médico: "), "el nombre del médico")
    correo = _correo(preguntar("Correo del médico: "))
    cedula = preguntar("Cédula profesional (Enter para dejarla pendiente): ").strip() or None
    titulo = preguntar("Institución que expidió el título (Enter = pendiente): ").strip() or None
    hash_ = auth.hash_contrasena(_pedir_contrasena())

    consultorio_id, medico_id = uuid.uuid4(), uuid.uuid4()
    motor = motor_dueno()
    try:
        with SesionApp(motor) as db:
            # RLS está forzado: ni el dueño inserta sin fijar antes el consultorio que va a crear.
            fijar_consultorio(db, consultorio_id)
            db.add(Consultorio(id=consultorio_id, nombre=nombre, slug=slug))
            db.flush()
            db.add(
                Usuario(
                    id=medico_id, consultorio_id=consultorio_id, nombre=medico, correo=correo,
                    rol="medico", contrasena_hash=hash_, cedula=cedula, institucion_titulo=titulo,
                )
            )  # fmt: skip
            db.commit()
    except IntegrityError as error:
        repetido = {
            "uq_consultorios_slug": "ese identificador ya lo usa otro consultorio",
            "uq_usuarios_correo": "ese correo ya tiene una cuenta",
        }.get(error.orig.diag.constraint_name)
        if repetido is None:
            raise
        raise ErrorOperador(repetido) from None
    finally:
        motor.dispose()
    auth.evento("consultorio_creado", usuario_id=medico_id, consultorio_id=consultorio_id)
    return f"Listo: {_visible(medico)} ya puede entrar.\nconsultorio: {consultorio_id}\nmédico: {medico_id}"


def contrasena() -> str:
    correo = _correo(preguntar("Correo de la cuenta: "))
    with SesionApp(get_engine()) as db:
        if rol_evade_rls(db.connection()):
            raise ErrorOperador("APP_DATABASE_URL falta o usa una cuenta con privilegios")
        fila = db.execute(text("SELECT * FROM auth_usuario_por_correo(:c)"), {"c": correo}).first()
        db.rollback()  # sin transacción abierta mientras alguien escribe
        if fila is None:
            raise ErrorOperador("no existe una cuenta con ese correo")
        print(f"Cuenta: {_visible(fila.nombre)} ({fila.rol}). Ctrl+C para cancelar.")
        hash_ = auth.hash_contrasena(_pedir_contrasena())

        usuario = auth.UsuarioSesion(fila.id, fila.nombre, fila.rol, fila.consultorio_id)
        fijar_consultorio(db, usuario.consultorio_id)
        # Primero la cuenta y después sus sesiones: un login simultáneo espera su turno y ya no
        # entra con la contraseña anterior (ver `auth._tomar_usuario`).
        cambio = db.execute(
            update(Usuario)
            .where(Usuario.id == usuario.id, Usuario.consultorio_id == usuario.consultorio_id)
            .values(contrasena_hash=hash_)
        )
        if cambio.rowcount != 1:
            raise ErrorOperador("la cuenta ya no existe")
        auth.revocar_sesiones(db, usuario)
        db.commit()
    auth.evento(
        "contrasena_restablecida", usuario_id=usuario.id, consultorio_id=usuario.consultorio_id
    )
    aviso = "" if fila.activo else "\nOjo: la cuenta está desactivada y sigue sin poder entrar."
    return f"Listo: contraseña cambiada y sesiones cerradas.{aviso}"


COMANDOS = {"alta": alta, "contrasena": contrasena}


def ejecutar(comando: Callable[[], str]) -> int:
    """Corre un comando y explica cómo terminó, sin contraseñas ni datos de la conexión."""
    try:
        print(comando())
    except ErrorOperador as error:
        print(f"No se cambió nada: {error}.", file=sys.stderr)
        return 1
    except SQLAlchemyError as error:
        # Solo el tipo: el mensaje del driver puede traer datos de la conexión.
        print(f"Falló la base de datos ({type(error).__name__}).", file=sys.stderr)
        return 1
    except Cancelado:
        print("\nCancelado: no se cambió nada.", file=sys.stderr)
        return 130
    except KeyboardInterrupt:
        # Fuera de una pregunta no se sabe si la base alcanzó a guardar.
        print(
            "\nInterrumpido: pudo haberse guardado. Comprueba el resultado antes de repetirlo"
            " (docs/operador.md).",
            file=sys.stderr,
        )
        return 130
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = Argumentos(prog="python -m app.operador", description=__doc__)
    parser.add_argument(
        "comando",
        choices=COMANDOS,
        help="alta: crea un consultorio y su primer médico · contrasena: la restablece",
    )
    comando = COMANDOS[parser.parse_args(argv).comando]
    # Como en `app.main`: sin esto, los eventos de acceso no aparecen.
    logging.basicConfig(level=logging.INFO)
    return ejecutar(comando)


if __name__ == "__main__":
    sys.exit(main())

"""Login, límites de intentos y sesiones (spec 001, ADR 0002).

Los intentos se confirman en la base antes de responder: si se anotaran en la transacción de la
petición, el rechazo los desharía y no habría límite.
"""

import hashlib
import ipaddress
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import fijar_consultorio
from app.models.acceso import Boleto2FA, IntentoLogin, SegundoFactor, Sesion, Usuario

logger = logging.getLogger("quirox.acceso")

_ARGON2 = PasswordHasher()
# Una ráfaga de logins espera su turno en vez de agotar la memoria. Mientras se tiene el turno solo
# se calcula, sin esperar a la base, así que no puede trabarse con sus bloqueos.
_CALCULOS = BoundedSemaphore(settings.contrasenas_simultaneas)
# Para gastar lo mismo cuando el correo no existe o el usuario está desactivado (A3).
_SENUELO = _ARGON2.hash(secrets.token_hex(16))
# Fila que cuenta un intento de la IP, sin importar el correo ni el resultado (A6). Las filas con
# un hash de correo son solo fallos (A4 y A7).
_CUALQUIER_CORREO = ""
# `usada_en` no se escribe en cada petición.
_REFRESCAR_USO = timedelta(minutes=5)


@dataclass(frozen=True)
class UsuarioSesion:
    id: uuid.UUID
    nombre: str
    rol: str
    consultorio_id: uuid.UUID


@dataclass(frozen=True)
class SesionVigente:
    id: uuid.UUID
    usuario: UsuarioSesion


@dataclass(frozen=True)
class Resultado:
    """`error` es el código HTTP, o None si todo salió bien."""

    error: int | None = None
    reintentar_en: int = 0
    demora: float = 0
    token: str = ""
    usuario: UsuarioSesion | None = None
    boleto: str = ""  # contraseña correcta pero falta el segundo paso (spec 001, T2)


def evento(nombre: str, **ids) -> None:
    """Solo ids: nunca correos, tokens ni nombres. QRX-011 los llevará a la bitácora."""
    logger.info("%s %s", nombre, " ".join(f"{k}={v}" for k, v in ids.items()))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalizar_correo(correo: str) -> str:
    return correo.strip().lower()


def hash_correo(correo: str) -> str:
    return hashlib.sha256(normalizar_correo(correo).encode()).hexdigest()


def hash_contrasena(contrasena: str) -> str:
    with _CALCULOS:
        return _ARGON2.hash(contrasena)


def contrasena_valida(contrasena: str) -> bool:
    return len(contrasena) >= settings.contrasena_minima


def verificar_hash(guardado: str, contrasena: str) -> bool:
    try:
        with _CALCULOS:
            return _ARGON2.verify(guardado, contrasena)
    except (VerificationError, InvalidHashError):
        return False


def ip_del_cliente(directa: str, reenviada: str | None, saltos: int) -> str:
    """Con `saltos` proxies de confianza, la IP es la que anotó el más lejano de ellos.

    Lo que esté más a la izquierda en `X-Forwarded-For` lo pudo escribir el cliente.
    """
    elegida = directa
    cadena = [x.strip() for x in (reenviada or "").split(",") if x.strip()]
    if 0 < saltos <= len(cadena):
        elegida = cadena[-saltos]
    for candidata in (elegida, directa):
        try:
            ip = ipaddress.ip_address(candidata)
        except ValueError:
            continue
        if isinstance(ip, ipaddress.IPv6Address):
            if ip.ipv4_mapped:
                return str(ip.ipv4_mapped)
            # Un cliente IPv6 suele tener un /64 completo: se cuenta como uno solo.
            return str(ipaddress.ip_network((ip, 64), strict=False).network_address)
        return str(ip)
    return directa


# --- Límites ------------------------------------------------------------------------------------


def _turno(db: Session, clave: str) -> None:
    """Uno a la vez por clave hasta el commit; si no, varios a la vez leerían la misma cuenta."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": clave})


def _segundos_hasta(momento: datetime) -> int:
    return max(1, int((momento - datetime.now(UTC)).total_seconds()) + 1)


def frenar_ip(db: Session, ip: str) -> int:
    """A6. Anota un intento de la IP; si ya superó el techo devuelve los segundos que faltan."""
    ventana = timedelta(minutes=settings.login_ventana_min)
    _turno(db, f"ip:{ip}")
    previos = db.scalars(
        select(IntentoLogin.creado_en)
        .where(
            IntentoLogin.ip == ip,
            IntentoLogin.correo_hash == _CUALQUIER_CORREO,
            IntentoLogin.creado_en > func.now() - ventana,
        )
        .order_by(IntentoLogin.creado_en.desc())
        .limit(settings.login_techo_ip)
    ).all()
    lleno = len(previos) >= settings.login_techo_ip
    if not lleno:
        db.add(IntentoLogin(correo_hash=_CUALQUIER_CORREO, ip=ip))
    db.commit()
    return _segundos_hasta(previos[-1] + ventana) if lleno else 0


def _bloqueo(db: Session, clave: str, ip: str | None) -> int:
    """A4. Segundos que faltan de bloqueo para esa clave desde esa IP, o desde cualquiera."""
    consulta = select(IntentoLogin.creado_en).where(IntentoLogin.correo_hash == clave)
    if ip is not None:
        consulta = consulta.where(IntentoLogin.ip == ip)
    fallos = db.scalars(
        consulta.order_by(IntentoLogin.creado_en.desc()).limit(settings.login_intentos)
    ).all()
    if len(fallos) < settings.login_intentos:
        return 0
    if fallos[0] - fallos[-1] > timedelta(minutes=settings.login_ventana_min):
        return 0
    fin = fallos[0] + timedelta(minutes=settings.login_bloqueo_min)
    return _segundos_hasta(fin) if fin > datetime.now(UTC) else 0


def _demora(db: Session, clave: str) -> float:
    """A7. Suma los fallos desde cualquier IP; solo demora, nunca bloquea."""
    fallos = db.scalar(
        select(func.count())
        .select_from(IntentoLogin)
        .where(
            IntentoLogin.correo_hash == clave,
            IntentoLogin.creado_en > func.now() - timedelta(hours=1),
        )
    )
    return settings.login_demora_s if fallos >= settings.login_techo_cuenta else 0


# --- Sesiones -----------------------------------------------------------------------------------


def _tomar_usuario(db: Session, usuario: UsuarioSesion) -> Usuario:
    """Lee al usuario y lo aparta hasta el commit.

    Crear una sesión y revocarlas pasan por aquí, así que nunca ocurren a la vez. También sirve
    para desactivar (QRX-032): primero se cambia `usuarios`, después se revocan sus sesiones.
    """
    return db.scalars(
        select(Usuario)
        .where(Usuario.id == usuario.id, Usuario.consultorio_id == usuario.consultorio_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one()


def _limpiar_intentos(db: Session) -> None:
    """La sesión ya se guardó: si esto falla, se anota y la persona entra igual."""
    try:
        # Si otra transacción retiene una fila, no se hace esperar a quien entra.
        db.execute(text("SET LOCAL lock_timeout = '300ms'"))
        db.execute(text("SELECT limpiar_intentos_login()"))
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("no se pudieron limpiar los intentos de login")


def iniciar_sesion(db: Session, correo: str, contrasena: str, ip: str) -> Resultado:
    if falta := frenar_ip(db, ip):
        evento("bloqueo", motivo="ip")
        return Resultado(error=429, reintentar_en=falta)

    clave = hash_correo(correo)
    demora = _demora(db, clave)
    _turno(db, f"correo:{clave}:{ip}")
    if falta := _bloqueo(db, clave, ip):
        db.rollback()
        evento("bloqueo", motivo="correo_ip")
        return Resultado(error=429, reintentar_en=falta, demora=demora)

    fila = db.execute(
        text("SELECT * FROM auth_usuario_por_correo(:c)"), {"c": normalizar_correo(correo)}
    ).first()
    utilizable = fila and fila.activo and fila.contrasena_hash.startswith("$argon2id$")
    coincide = verificar_hash(fila.contrasena_hash if utilizable else _SENUELO, contrasena)
    if not (utilizable and coincide):
        db.add(IntentoLogin(correo_hash=clave, ip=ip))
        db.commit()
        evento("login_fallido", usuario_id=fila.id if fila else None)
        return Resultado(error=401, demora=demora)

    usuario = UsuarioSesion(fila.id, fila.nombre, fila.rol, fila.consultorio_id)
    fijar_consultorio(db, usuario.consultorio_id)
    # S4: mientras se calculaba el hash pudo cambiar la contraseña o desactivarse la cuenta. Si
    # cambió el hash se verifica otra vez: otro login pudo renovarlo con la misma contraseña.
    vigente = _tomar_usuario(db, usuario)
    if not vigente.activo or (
        vigente.contrasena_hash != fila.contrasena_hash
        and not verificar_hash(vigente.contrasena_hash, contrasena)
    ):
        db.rollback()
        evento("login_fallido", usuario_id=usuario.id)
        return Resultado(error=401, demora=demora)
    if _ARGON2.check_needs_rehash(vigente.contrasena_hash):
        vigente.contrasena_hash = hash_contrasena(contrasena)
    if db.scalar(
        select(SegundoFactor.id).where(
            SegundoFactor.usuario_id == usuario.id, SegundoFactor.activo_en.is_not(None)
        )
    ):
        boleto = _emitir_boleto(db, usuario)
        evento("login_2fa_pendiente", usuario_id=usuario.id)
        _limpiar_intentos(db)
        return Resultado(boleto=boleto, demora=demora)
    token = abrir_sesion(db, usuario)
    evento("login_ok", usuario_id=usuario.id, consultorio_id=usuario.consultorio_id)
    _limpiar_intentos(db)
    return Resultado(token=token, usuario=usuario, demora=demora)


def abrir_sesion(db: Session, usuario: UsuarioSesion) -> str:
    """Crea la sesión y confirma. Quien llama ya verificó todo lo que hacía falta."""
    token = secrets.token_urlsafe(32)
    db.add(
        Sesion(
            consultorio_id=usuario.consultorio_id,
            usuario_id=usuario.id,
            token_hash=hash_token(token),
            expira_en=datetime.now(UTC) + timedelta(days=settings.sesion_vida_dias),
        )
    )
    db.commit()
    return token


def _emitir_boleto(db: Session, usuario: UsuarioSesion) -> str:
    """Un solo boleto vivo por persona: pedir otro no devuelve los intentos del anterior."""
    # Empieza con el consultorio para que el segundo paso lo fije antes de buscarlo (RLS).
    token = f"{usuario.consultorio_id}.{secrets.token_urlsafe(32)}"
    db.execute(
        delete(Boleto2FA).where(
            Boleto2FA.consultorio_id == usuario.consultorio_id, Boleto2FA.usuario_id == usuario.id
        )
    )
    db.add(
        Boleto2FA(
            consultorio_id=usuario.consultorio_id,
            usuario_id=usuario.id,
            token_hash=hash_token(token),
            expira_en=datetime.now(UTC) + timedelta(minutes=settings.boleto_vida_min),
        )
    )
    db.commit()
    return token


def resolver_sesion(db: Session, token: str | None) -> SesionVigente | None:
    """Sesión vigente del token, con el rol actual, y el consultorio ya fijado en `db`.

    También la usa el WebSocket (QRX-010), que no pasa por las dependencias HTTP.
    """
    if not token:
        return None
    fila = db.execute(
        text("SELECT * FROM auth_sesion(:t, :i)"),
        {"t": hash_token(token), "i": timedelta(hours=settings.sesion_inactividad_h)},
    ).first()
    if fila is None:
        return None
    fijar_consultorio(db, fila.consultorio_id)
    if datetime.now(UTC) - fila.usada_en > _REFRESCAR_USO:
        db.execute(update(Sesion).where(Sesion.id == fila.id).values(usada_en=func.now()))
        db.commit()
    return SesionVigente(
        fila.id, UsuarioSesion(fila.usuario_id, fila.nombre, fila.rol, fila.consultorio_id)
    )


def revocar_sesiones(
    db: Session, usuario: UsuarioSesion, *, solo: uuid.UUID | None = None,
    menos: uuid.UUID | None = None,
) -> None:  # fmt: skip
    """Sin confirmar: quien llama decide en qué transacción ocurre.

    Un boleto del segundo paso pendiente tampoco sobrevive a una revocación (contraseña nueva).
    """
    db.execute(
        delete(Boleto2FA).where(
            Boleto2FA.consultorio_id == usuario.consultorio_id,
            Boleto2FA.usuario_id == usuario.id,
        )
    )
    consulta = update(Sesion).where(
        Sesion.consultorio_id == usuario.consultorio_id,
        Sesion.usuario_id == usuario.id,
        Sesion.revocada_en.is_(None),
    )
    if solo:
        consulta = consulta.where(Sesion.id == solo)
    if menos:
        consulta = consulta.where(Sesion.id != menos)
    db.execute(consulta.values(revocada_en=func.now()))


def cerrar_sesion(db: Session, sesion: SesionVigente) -> None:
    revocar_sesiones(db, sesion.usuario, solo=sesion.id)
    db.commit()
    evento("logout", usuario_id=sesion.usuario.id, consultorio_id=sesion.usuario.consultorio_id)


def cambiar_contrasena(
    db: Session, sesion: SesionVigente, actual: str, nueva: str, ip: str
) -> Resultado:
    if not contrasena_valida(nueva):
        return Resultado(error=422)
    if falta := frenar_ip(db, ip):
        return Resultado(error=429, reintentar_en=falta)
    # El límite es por sesión y desde cualquier IP: una cookie robada no sirve para adivinar la
    # contraseña, y quien la conoce puede entrar de nuevo y cambiarla.
    clave = hash_token(f"contrasena:{sesion.id}")
    _turno(db, clave)
    if falta := _bloqueo(db, clave, None):
        db.rollback()
        return Resultado(error=429, reintentar_en=falta)
    usuario = _tomar_usuario(db, sesion.usuario)
    if not verificar_hash(usuario.contrasena_hash, actual):
        db.add(IntentoLogin(correo_hash=clave, ip=ip))
        db.commit()
        return Resultado(error=403)
    usuario.contrasena_hash = hash_contrasena(nueva)
    revocar_sesiones(db, sesion.usuario, menos=sesion.id)
    db.commit()
    evento(
        "contrasena_cambiada", usuario_id=usuario.id, consultorio_id=sesion.usuario.consultorio_id
    )
    return Resultado()

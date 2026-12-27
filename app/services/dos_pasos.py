"""Segundo paso del login: TOTP (RFC 6238) y códigos de respaldo (spec 001, T1-T5)."""

import base64
import hmac
import logging
import secrets
import struct
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha1, sha256
from urllib.parse import quote

import segno
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import fijar_consultorio
from app.models.acceso import Boleto2FA, CodigoRespaldo, IntentoLogin, SegundoFactor, Usuario
from app.services import auth

logger = logging.getLogger("quirox.acceso")

PASO_S = 30
VENTANA = 1  # se acepta el paso anterior y el siguiente por desfase del reloj del teléfono


def paso_en(segundos: float) -> int:
    return int(segundos // PASO_S)


def codigo_totp(secreto: bytes, paso: int, digitos: int = 6) -> str:
    """HOTP (RFC 4226) con el paso de tiempo como contador."""
    resumen = hmac.new(secreto, struct.pack(">Q", paso), sha1).digest()
    inicio = resumen[-1] & 0x0F
    numero = struct.unpack(">I", resumen[inicio : inicio + 4])[0] & 0x7FFFFFFF
    return str(numero % 10**digitos).zfill(digitos)


def paso_valido(secreto: bytes, codigo: str, paso_actual: int) -> int | None:
    """El paso al que corresponde `codigo` dentro de la ventana, o None.

    Compara todos los pasos de la ventana sin cortar al primer acierto, para no filtrar cuál fue.
    """
    acierto = None
    for paso in range(paso_actual - VENTANA, paso_actual + VENTANA + 1):
        if hmac.compare_digest(codigo_totp(secreto, paso), codigo):
            acierto = paso
    return acierto


class LlaveIncorrecta(Exception):
    """La llave del entorno falta, no mide 32 bytes o no abre el dato guardado."""


def nuevo_secreto() -> bytes:
    return secrets.token_bytes(20)  # 160 bits, el tamaño de la clave SHA-1 del RFC


def _aes(llave: bytes | None) -> AESGCM:
    if not isinstance(llave, bytes) or len(llave) != 32:
        raise LlaveIncorrecta("la llave de cifrado debe ser de 32 bytes")
    return AESGCM(llave)


def cifrar(secreto: bytes, llave: bytes | None, fila: str = "") -> bytes:
    """AES-256-GCM con nonce aleatorio al frente. Sin llave válida falla: nunca guarda en claro.

    `fila` (consultorio y usuario) va como dato asociado: un secreto copiado a otra fila no abre.
    """
    nonce = secrets.token_bytes(12)
    return nonce + _aes(llave).encrypt(nonce, secreto, b"quirox-totp|" + fila.encode())


def descifrar(guardado: bytes, llave: bytes | None, fila: str = "") -> bytes:
    try:
        return _aes(llave).decrypt(guardado[:12], guardado[12:], b"quirox-totp|" + fila.encode())
    except InvalidTag as error:
        raise LlaveIncorrecta("la llave no abre el secreto guardado") from error


def hash_codigo(codigo: str, llave: bytes | None = None) -> str:
    """HMAC de un código de respaldo con la llave del entorno: un volcado de la base no basta
    para probar candidatos sin conexión. Tolera mayúsculas, espacios y guiones al escribirlo."""
    limpio = "".join(c for c in codigo.lower() if c.isalnum())
    return hmac.new(llave or b"", limpio.encode(), sha256).hexdigest()


def codigos_respaldo(cantidad: int = 10, llave: bytes | None = None) -> tuple[list[str], list[str]]:
    """Códigos de un solo uso (50 bits cada uno) y sus hashes; solo los hashes se guardan."""
    claros = []
    for _ in range(cantidad):
        crudo = base64.b32encode(secrets.token_bytes(10)).decode().lower()[:10]
        claros.append(f"{crudo[:5]}-{crudo[5:]}")
    return claros, [hash_codigo(c, llave) for c in claros]


def uri_otpauth(secreto: bytes, cuenta: str, emisor: str) -> str:
    clave = base64.b32encode(secreto).decode().rstrip("=")
    return (
        f"otpauth://totp/{quote(emisor, safe='')}:{quote(cuenta, safe='')}"
        f"?secret={clave}&issuer={quote(emisor, safe='')}&algorithm=SHA1&digits=6&period={PASO_S}"
    )


def matriz_qr(texto: str) -> list[list[bool]]:
    """Módulos del QR como matriz: la pantalla los dibuja como SVG (el CSP bloquea imágenes data:)."""
    return [[bool(m) for m in fila] for fila in segno.make(texto, error="m", micro=False).matrix]


# --- Activación y segundo paso del login (necesitan la base) ------------------------------------


def reloj() -> float:
    """Las pruebas la reemplazan: ninguna espera el reloj de verdad."""
    return time.time()


def _llave() -> bytes | None:
    if not settings.llave_dos_pasos:
        return None
    try:
        return base64.b64decode(settings.llave_dos_pasos, validate=True)
    except ValueError:
        return None


def _fila(consultorio_id: uuid.UUID, usuario_id: uuid.UUID) -> str:
    return f"{consultorio_id}:{usuario_id}"


@dataclass(frozen=True)
class Activacion:
    clave: str
    uri: str
    matriz: list[list[bool]]


def iniciar_activacion(db: Session, usuario: auth.UsuarioSesion) -> Activacion | None:
    """Secreto nuevo, pendiente hasta que se confirme un primer código. None: ya está activo."""
    auth._tomar_usuario(db, usuario)
    actual = db.scalars(
        select(SegundoFactor).where(SegundoFactor.usuario_id == usuario.id).with_for_update()
    ).first()
    if actual and actual.activo_en:
        db.rollback()
        return None
    secreto = nuevo_secreto()
    cifrado = cifrar(
        secreto, _llave(), _fila(usuario.consultorio_id, usuario.id)
    )  # sin llave válida falla cerrado, antes de guardar nada
    if actual:
        actual.secreto_cifrado = cifrado
    else:
        db.add(
            SegundoFactor(
                consultorio_id=usuario.consultorio_id,
                usuario_id=usuario.id,
                secreto_cifrado=cifrado,
            )
        )
    correo = db.scalar(select(Usuario.correo).where(Usuario.id == usuario.id))
    try:
        db.commit()
    except IntegrityError:  # dos activaciones a la vez: gana la primera
        db.rollback()
        return None
    uri = uri_otpauth(secreto, correo, "Quirox")
    return Activacion(base64.b32encode(secreto).decode().rstrip("="), uri, matriz_qr(uri))


def activar(
    db: Session, sesion: auth.SesionVigente, contrasena: str, codigo: str, ip: str
) -> tuple[auth.Resultado, list[str]]:
    """Confirma la contraseña y el primer código; entrega los códigos de respaldo, una sola vez.

    Pide la contraseña porque una cookie robada no debe poder inscribir el TOTP del atacante, y al
    terminar cierra las demás sesiones. El límite es por sesión, desde cualquier IP.
    """
    usuario = sesion.usuario
    if falta := auth.frenar_ip(db, ip):
        return auth.Resultado(error=429, reintentar_en=falta), []
    clave = auth.hash_token(f"2fa-activar:{sesion.id}")
    auth._turno(db, clave)
    if falta := auth._bloqueo(db, clave, None):
        db.rollback()
        return auth.Resultado(error=429, reintentar_en=falta), []
    propio = auth._tomar_usuario(db, usuario)
    factor = db.scalars(
        select(SegundoFactor)
        .where(SegundoFactor.usuario_id == usuario.id, SegundoFactor.activo_en.is_(None))
        .with_for_update()
    ).first()
    paso = None
    if auth.verificar_hash(propio.contrasena_hash, contrasena):
        if factor is not None and codigo.isascii():
            secreto = descifrar(
                factor.secreto_cifrado, _llave(), _fila(usuario.consultorio_id, usuario.id)
            )
            paso = paso_valido(secreto, codigo, paso_en(reloj()))
        error = 401 if paso is None else None
    else:
        error = 403
    if error is not None:
        db.add(IntentoLogin(correo_hash=clave, ip=ip))
        db.commit()
        return auth.Resultado(error=error), []
    factor.activo_en = datetime.now(UTC)
    factor.ultimo_paso = paso
    claros, hashes = codigos_respaldo(llave=_llave())
    db.execute(delete(CodigoRespaldo).where(CodigoRespaldo.usuario_id == usuario.id))
    db.add_all(
        CodigoRespaldo(
            consultorio_id=usuario.consultorio_id, usuario_id=usuario.id, codigo_hash=hash_
        )
        for hash_ in hashes
    )
    auth.revocar_sesiones(db, usuario, menos=sesion.id)
    db.commit()
    auth.evento("2fa_activado", usuario_id=usuario.id)
    return auth.Resultado(), claros


def tiene_segundo_paso(db: Session, usuario_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(SegundoFactor.id).where(
                SegundoFactor.usuario_id == usuario_id, SegundoFactor.activo_en.is_not(None)
            )
        )
        is not None
    )


def _acepta(db: Session, usuario_id: uuid.UUID, codigo: str) -> bool:
    """T3 y T5: cada código, de respaldo o TOTP, se consume con un UPDATE condicional."""
    factor = db.scalars(
        select(SegundoFactor)
        .where(SegundoFactor.usuario_id == usuario_id, SegundoFactor.activo_en.is_not(None))
        .with_for_update()
    ).first()
    codigo = codigo.strip()
    if factor is None or not codigo.isascii():
        return False
    limpio = codigo.replace(" ", "")
    if limpio.isdigit() and len(limpio) == 6:
        try:
            secreto = descifrar(
                factor.secreto_cifrado, _llave(), _fila(factor.consultorio_id, usuario_id)
            )
        except LlaveIncorrecta:
            logger.error("el segundo paso no puede verificar: falta la llave o no abre el secreto")
            return False
        paso = paso_valido(secreto, limpio, paso_en(reloj()))
        if paso is None:
            return False
        gastado = db.execute(
            update(SegundoFactor)
            .where(
                SegundoFactor.id == factor.id,
                or_(SegundoFactor.ultimo_paso.is_(None), SegundoFactor.ultimo_paso < paso),
            )
            .values(ultimo_paso=paso)
        )
        return gastado.rowcount == 1
    usado = db.execute(
        update(CodigoRespaldo)
        .where(
            CodigoRespaldo.usuario_id == usuario_id,
            CodigoRespaldo.codigo_hash == hash_codigo(codigo, _llave()),
            CodigoRespaldo.usado_en.is_(None),
        )
        .values(usado_en=func.now())
    )
    return usado.rowcount == 1


def completar_login(db: Session, boleto: str, codigo: str, ip: str) -> auth.Resultado:
    """Segundo paso (T2, T4): sin sesión, solo con el boleto que dio la contraseña."""
    if falta := auth.frenar_ip(db, ip):
        return auth.Resultado(error=429, reintentar_en=falta)
    prefijo, _, _ = boleto.partition(".")
    try:
        consultorio = uuid.UUID(prefijo)
    except ValueError:
        return auth.Resultado(error=401)
    # El boleto empieza con el consultorio: se fija y el resto se busca con RLS, sin sesión.
    fijar_consultorio(db, consultorio)
    hallado = db.scalars(
        select(Boleto2FA).where(
            Boleto2FA.token_hash == auth.hash_token(boleto), Boleto2FA.expira_en > func.now()
        )
    ).first()
    if hallado is None:
        db.rollback()
        return auth.Resultado(error=401)
    # Primero la persona y después el boleto: el mismo orden que el login y el cambio de contraseña.
    usuario = auth._tomar_usuario(db, auth.UsuarioSesion(hallado.usuario_id, "", "", consultorio))
    pendiente = db.scalars(
        select(Boleto2FA).where(Boleto2FA.id == hallado.id).with_for_update()
    ).first()
    # S4 otra vez: entre los dos pasos pudo desactivarse la cuenta o cambiar la contraseña.
    if pendiente is None or not usuario.activo:
        db.rollback()
        return auth.Resultado(error=401)
    clave = auth.hash_correo(usuario.correo)
    # Tope por persona desde cualquier IP: quien ya sabe la contraseña no adivina el código
    # rotando de IP.
    por_persona = auth.hash_token(f"2fa:{usuario.id}")
    if falta := max(auth._bloqueo(db, clave, ip), auth._bloqueo(db, por_persona, None)):
        db.rollback()
        return auth.Resultado(error=429, reintentar_en=falta)
    if pendiente.intentos >= settings.boleto_intentos:
        db.delete(pendiente)
        db.commit()
        return auth.Resultado(error=401)
    pendiente.intentos += 1
    if not _acepta(db, usuario.id, codigo):
        db.add(IntentoLogin(correo_hash=clave, ip=ip))
        db.add(IntentoLogin(correo_hash=por_persona, ip=ip))
        if pendiente.intentos >= settings.boleto_intentos:
            db.delete(pendiente)
        db.commit()
        auth.evento("login_2fa_fallido", usuario_id=usuario.id)
        return auth.Resultado(error=401)
    db.delete(pendiente)
    sesion = auth.UsuarioSesion(usuario.id, usuario.nombre, usuario.rol, usuario.consultorio_id)
    token = auth.abrir_sesion(db, sesion)
    auth.evento("login_ok", usuario_id=usuario.id, consultorio_id=usuario.consultorio_id)
    return auth.Resultado(token=token, usuario=sesion)

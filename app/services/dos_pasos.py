"""Segundo paso del login: TOTP (RFC 6238) y códigos de respaldo (spec 001, T1-T5)."""

import base64
import hmac
import secrets
import struct
from hashlib import sha1, sha256
from urllib.parse import quote

import segno
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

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


def cifrar(secreto: bytes, llave: bytes | None) -> bytes:
    """AES-256-GCM con nonce aleatorio al frente. Sin llave válida falla: nunca guarda en claro."""
    nonce = secrets.token_bytes(12)
    return nonce + _aes(llave).encrypt(nonce, secreto, b"quirox-totp")


def descifrar(guardado: bytes, llave: bytes | None) -> bytes:
    try:
        return _aes(llave).decrypt(guardado[:12], guardado[12:], b"quirox-totp")
    except InvalidTag as error:
        raise LlaveIncorrecta("la llave no abre el secreto guardado") from error


def hash_codigo(codigo: str) -> str:
    """Hash de un código de respaldo; tolera mayúsculas, espacios y guiones al escribirlo."""
    limpio = "".join(c for c in codigo.lower() if c.isalnum())
    return sha256(limpio.encode()).hexdigest()


def codigos_respaldo(cantidad: int = 10) -> tuple[list[str], list[str]]:
    """Códigos de un solo uso (50 bits cada uno) y sus hashes; solo los hashes se guardan."""
    claros = []
    for _ in range(cantidad):
        crudo = base64.b32encode(secrets.token_bytes(10)).decode().lower()[:10]
        claros.append(f"{crudo[:5]}-{crudo[5:]}")
    return claros, [hash_codigo(c) for c in claros]


def uri_otpauth(secreto: bytes, cuenta: str, emisor: str) -> str:
    clave = base64.b32encode(secreto).decode().rstrip("=")
    return (
        f"otpauth://totp/{quote(emisor, safe='')}:{quote(cuenta, safe='')}"
        f"?secret={clave}&issuer={quote(emisor, safe='')}&algorithm=SHA1&digits=6&period={PASO_S}"
    )


def matriz_qr(texto: str) -> list[list[bool]]:
    """Módulos del QR como matriz: la pantalla los dibuja como SVG (el CSP bloquea imágenes data:)."""
    return [[bool(m) for m in fila] for fila in segno.make(texto, error="m", micro=False).matrix]

"""Segundo paso del login: TOTP (RFC 6238) y códigos de respaldo (spec 001, T1-T5)."""

import hmac
import struct
from hashlib import sha1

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

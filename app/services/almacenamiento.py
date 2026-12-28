"""Almacenamiento privado de archivos y entrega por URL firmada (ADR 0004, spec 002 U3–U8, U12–U14).

Los servicios solo conocen una clave opaca y aleatoria. En producción irá un depósito de objetos
privado (proveedor por elegir, ADR 0004); en desarrollo y pruebas, el disco local o un Fake.
La entrega la hace siempre Quirox: la URL firmada solo prueba que alguien con sesión la pidió hace
poco, y quien descarga debe además tener sesión, permiso y consultorio.
"""

import hashlib
import hmac
import os
import re
import secrets
import tempfile
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Protocol

# Valores propuestos, no verificados con el cliente (spec 002: {tamaño máximo}, {archivos por liga},
# {vida url firmada}, ADR 0004).
MAXIMO_BYTES = 10 * 1024 * 1024
MAXIMO_POR_LIGA = 10
VIDA_URL = timedelta(minutes=5)

# Se decide por los primeros bytes, nunca por la extensión ni por el Content-Type del cliente (U3).
_FIRMAS: tuple[tuple[str, bytes], ...] = (
    ("application/pdf", b"%PDF-"),
    ("image/jpeg", b"\xff\xd8\xff"),
    ("image/png", b"\x89PNG\r\n\x1a\n"),
)
TIPOS_PERMITIDOS = ("application/pdf", "image/jpeg", "image/png", "image/webp")
_CLAVE = re.compile(r"[0-9a-f]{32,64}")


def detectar_tipo(cabeza: bytes) -> str | None:
    for tipo, firma in _FIRMAS:
        if cabeza.startswith(firma):
            return tipo
    if cabeza[:4] == b"RIFF" and cabeza[8:12] == b"WEBP":
        return "image/webp"
    return None


def clave_nueva() -> str:
    """Aleatoria: no lleva el nombre del cliente ni datos del paciente (U6)."""
    return secrets.token_hex(24)


class Almacenamiento(Protocol):
    def guardar(self, clave: str, datos: bytes) -> None: ...
    def abrir(self, clave: str) -> bytes: ...
    def borrar(self, clave: str) -> None: ...


class AlmacenDisco:
    """Desarrollo: archivos con permisos 0600 bajo una carpeta que no se sirve."""

    def __init__(self, raiz: Path):
        self.raiz = raiz

    def _ruta(self, clave: str) -> Path:
        if not _CLAVE.fullmatch(clave):
            raise ValueError("clave de almacén inválida")
        return self.raiz / clave

    def guardar(self, clave: str, datos: bytes) -> None:
        self.raiz.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor = os.open(self._ruta(clave), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as archivo:
            archivo.write(datos)

    def abrir(self, clave: str) -> bytes:
        return self._ruta(clave).read_bytes()

    def borrar(self, clave: str) -> None:
        self._ruta(clave).unlink(missing_ok=True)


class AlmacenFake:
    def __init__(self) -> None:
        self._objetos: dict[str, bytes] = {}

    def guardar(self, clave: str, datos: bytes) -> None:
        self._objetos[clave] = datos

    def abrir(self, clave: str) -> bytes:
        return self._objetos[clave]

    leer = abrir

    def borrar(self, clave: str) -> None:
        self._objetos.pop(clave, None)

    def claves(self) -> list[str]:
        return list(self._objetos)


class EscanerDeArchivos(Protocol):
    def escanear(self, datos: bytes) -> str:
        """`limpio`, `infectado` o `pendiente` (todavía sin veredicto)."""
        ...


class EscanerPendiente:
    """Mientras no haya motor de escaneo (ADR 0004: por elegir) nada queda `limpio`: no se descarga."""

    def escanear(self, datos: bytes) -> str:
        return "pendiente"


class EscanerFake:
    def __init__(self, resultado: str = "limpio"):
        self.resultado = resultado

    def escanear(self, datos: bytes) -> str:
        return self.resultado


_almacen: Almacenamiento | None = None


def almacen_por_omision() -> Almacenamiento:
    global _almacen
    if _almacen is None:
        raiz = os.environ.get("QUIROX_ALMACEN") or str(
            Path(tempfile.gettempdir()) / "quirox-almacen"
        )
        _almacen = AlmacenDisco(Path(raiz))
    return _almacen


def escaner_por_omision() -> EscanerDeArchivos:
    return EscanerPendiente()


# --- URL firmada -----------------------------------------------------------------------------

# Sin QUIROX_LLAVE_URLS cada proceso usa una llave propia: las URL (de 5 min) no sobreviven a un
# reinicio ni sirven entre instancias. En producción debe fijarse; queda como deuda de despliegue.
_LLAVE = (os.environ.get("QUIROX_LLAVE_URLS") or secrets.token_hex(32)).encode()


def _mac(archivo_id: uuid.UUID, vence: int) -> str:
    return hmac.new(_LLAVE, f"{archivo_id}|{vence}".encode(), hashlib.sha256).hexdigest()


def firmar(archivo_id: uuid.UUID) -> tuple[int, str]:
    vence = int(time.time() + VIDA_URL.total_seconds())
    return vence, _mac(archivo_id, vence)


_FIRMA = re.compile(r"[0-9a-f]{64}")


def firma_valida(archivo_id: uuid.UUID, vence: int, firma: str) -> bool:
    # `compare_digest` falla con texto no ASCII: lo que no tiene la forma de una firma ni se compara.
    if not _FIRMA.fullmatch(firma):
        return False
    return hmac.compare_digest(_mac(archivo_id, vence), firma) and time.time() <= vence


# --- Cuerpo de las subidas -------------------------------------------------------------------

# Starlette guarda en disco todo el cuerpo multipart antes de llamar al manejador: el corte tiene
# que ocurrir antes, en este middleware. El margen cubre las cabeceras de cada parte del formulario.
MARGEN_CUERPO = 64 * 1024
_RUTAS_DE_SUBIDA = re.compile(
    r"/api/ligas/[^/]+/documentos|/api/documentos|/api/consultas/[^/]+/dictado"
)


class LimiteDeCuerpo:
    """Rechaza con 413 una subida cuyo cuerpo pasa del máximo, sin esperar a que termine de llegar."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not _RUTAS_DE_SUBIDA.fullmatch(scope["path"])
        ):
            return await self.app(scope, receive, send)
        limite = MAXIMO_BYTES + MARGEN_CUERPO
        declarado = dict(scope["headers"]).get(b"content-length")
        if declarado is not None and (not declarado.isdigit() or int(declarado) > limite):
            return await _rechazar(send)

        recibido = 0

        async def contado():
            nonlocal recibido
            mensaje = await receive()
            if mensaje["type"] == "http.request":
                recibido += len(mensaje.get("body", b""))
                if recibido > limite:
                    return {"type": "http.disconnect"}  # sin Content-Length: se corta la conexión
            return mensaje

        await self.app(scope, contado, send)


async def _rechazar(send) -> None:
    cuerpo = b'{"detail":"el archivo es demasiado grande"}'
    await send({"type": "http.response.start", "status": 413, "headers": [
        (b"content-type", b"application/json"), (b"content-length", str(len(cuerpo)).encode()),
        (b"connection", b"close"),
    ]})  # fmt: skip
    await send({"type": "http.response.body", "body": cuerpo})

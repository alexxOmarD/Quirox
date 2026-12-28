"""Proveedores de IA detrás de interfaces propias (ADR 0005, spec 002 §D y P).

Aquí no hay ningún proveedor real: ni SDK, ni llaves, ni red. Hay dos interfaces, un Fake con
estado para cada una (lo único que usa CI) y `SinProveedor`, lo que corre mientras nadie elija un
proveedor: siempre falla, y el dictado cae en captura manual con el audio guardado (D8).

El ADR 0005 llama `ModeloDeTexto` a lo que la tarea QRX-016 llama `Estructurador`; el nombre de la
tarea manda y el ADR sigue «proposed».
"""

import os
from dataclasses import dataclass, field
from typing import Any, Protocol


class ProveedorFallo(Exception):
    """El proveedor no respondió bien, no está configurado o tardó de más."""


class Transcriptor(Protocol):
    nombre: str
    modelo: str

    def transcribir(self, audio: bytes, tipo: str) -> str:
        """Audio → texto. Recibe solo el audio y su tipo: nada del paciente (P5)."""
        ...


class Estructurador(Protocol):
    nombre: str
    modelo: str

    def estructurar(self, transcripcion: str) -> Any:
        """Texto → objeto JSON con la nota. Es contenido sin validar (D3): lo valida quien llama.

        Recibe solo la transcripción (P5). No tiene herramientas, red ni base de datos (ADR 0005).
        """
        ...


@dataclass
class Proveedores:
    transcriptor: Transcriptor
    estructurador: Estructurador


class SinProveedor:
    """Lo que hay mientras no se elija proveedor: toda llamada falla."""

    nombre = "ninguno"
    modelo = "ninguno"

    def transcribir(self, audio: bytes, tipo: str) -> str:
        raise ProveedorFallo("no hay proveedor de transcripción configurado")

    def estructurar(self, transcripcion: str) -> Any:
        raise ProveedorFallo("no hay proveedor de estructuración configurado")


@dataclass
class TranscriptorFake:
    """Devuelve `texto`, falla si se le pide o tarda `demora` segundos. Anota cada llamada."""

    texto: str = ""
    falla: bool = False
    demora: float = 0.0
    nombre: str = "fake"
    modelo: str = "fake-transcriptor"
    llamadas: list[tuple[bytes, str]] = field(default_factory=list)

    def transcribir(self, audio: bytes, tipo: str) -> str:
        import time

        self.llamadas.append((audio, tipo))
        if self.demora:
            time.sleep(self.demora)
        if self.falla:
            raise ProveedorFallo("transcriptor de mentira caído")
        return self.texto


@dataclass
class EstructuradorFake:
    """Devuelve `salida` tal cual (puede ser basura a propósito). Anota cada llamada."""

    salida: Any = field(default_factory=dict)
    falla: bool = False
    demora: float = 0.0
    nombre: str = "fake"
    modelo: str = "fake-estructurador"
    llamadas: list[str] = field(default_factory=list)

    def estructurar(self, transcripcion: str) -> Any:
        import time

        self.llamadas.append(transcripcion)
        if self.demora:
            time.sleep(self.demora)
        if self.falla:
            raise ProveedorFallo("estructurador de mentira caído")
        return self.salida


def ia_global_encendida() -> bool:
    """Interruptor global por entorno (ADR 0005 §7): apagado por omisión."""
    return os.environ.get("QUIROX_IA") == "1"


def proveedores_por_omision() -> Proveedores | None:
    """`None` = la IA está apagada en este entorno. Encendida sin proveedor elegido, falla."""
    if not ia_global_encendida():
        return None
    return Proveedores(SinProveedor(), SinProveedor())

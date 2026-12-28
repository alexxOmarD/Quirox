"""Dictado por voz que llena la nota (QRX-016, spec 002 D1 a D10).

La IA solo propone. Cada respuesta que no es una propuesta trae `captura_manual: true`: la
pantalla la convierte en la captura de siempre, con la nota intacta.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse

from app.deps import BaseDatos, UsuarioActual, requiere
from app.routers.documentos import almacen_actual
from app.schemas.base import Entrada, Id
from app.services import almacenamiento, bitacora, consultas, dictado
from app.services.proveedores_ia import Proveedores, proveedores_por_omision

router = APIRouter(prefix="/api", tags=["dictado"])


def proveedores_actuales() -> Proveedores | None:
    """`None` = IA apagada por entorno. Las pruebas la reemplazan por Fakes."""
    return proveedores_por_omision()


ProveedoresActuales = Annotated[Proveedores | None, Depends(proveedores_actuales)]
Almacen = Annotated[almacenamiento.Almacenamiento, Depends(almacen_actual)]


class Decision(Entrada):
    accion: Literal["aceptar", "editar", "descartar"]
    valor: Any = None  # solo con «editar»; se valida como la captura manual


class Resolucion(Entrada):
    """Lo que el médico decidió de cada sección; las que no menciona se quedan como están."""

    version: int  # la versión de la nota que tiene a la vista (N13)
    signos_vitales: Decision | None = None
    observaciones: Decision | None = None
    exploracion: Decision | None = None
    diagnosticos: Decision | None = None
    plan: Decision | None = None


def _manual(estado: int, detalle: str, **extra: Any) -> JSONResponse:
    return JSONResponse({"detail": detalle, "captura_manual": True, **extra}, estado)


class _Respuesta(Exception):
    """Una respuesta ya armada, para salir de `_errores` sin repetir `try` en cada ruta."""

    def __init__(self, respuesta: JSONResponse):
        self.respuesta = respuesta


@contextmanager
def _errores() -> Iterator[None]:
    """Lo que falla antes de hablar con un proveedor."""
    try:
        yield
    except (consultas.NoEncontrada, dictado.NoHayAudio, bitacora.NoEncontrada):
        raise _Respuesta(JSONResponse({"detail": "no encontrado"}, 404)) from None
    except consultas.NoEsAutor:
        detalle = "solo quien escribió la nota puede dictarla"
        raise _Respuesta(JSONResponse({"detail": detalle}, 403)) from None
    except consultas.YaCerrada:
        raise _Respuesta(JSONResponse({"detail": "la nota ya no es un borrador"}, 409)) from None
    except consultas.VersionVieja:
        raise _Respuesta(
            JSONResponse({"detail": "la nota cambió desde que la abriste"}, 409)
        ) from None
    except bitacora.YaResuelta:
        raise _Respuesta(
            JSONResponse({"detail": "la propuesta ya se resolvió o se cerró"}, 409)
        ) from None
    except dictado.AudioNoPermitido:
        raise _Respuesta(_manual(415, "el audio debe ser WebM o MP4")) from None
    except dictado.AudioMuyGrande:
        raise _Respuesta(_manual(413, "el audio es demasiado grande")) from None
    except dictado.IaNoDisponible:
        raise _Respuesta(_manual(403, "la IA no está disponible para este paciente")) from None
    except dictado.LimiteExcedido:
        raise _Respuesta(_manual(429, "llegaste al límite de dictados por hora")) from None
    except dictado.SeccionInvalida as error:
        raise _Respuesta(JSONResponse({"detail": error.detalle}, 422)) from None


def _contestar(db: BaseDatos, preparado: dictado.Preparado, proveedores: Proveedores):
    """Los tres tiempos: se confirma el audio, se habla con los proveedores sin transacción
    abierta, y se registra lo que pasó."""
    db.commit()
    resultado = dictado.llamar(preparado, proveedores)
    salida = dictado.concluir(db, preparado, resultado)
    db.commit()
    base = {"solicitud_id": str(salida.solicitud_id), "audio_id": str(salida.audio_id)}
    if resultado.estado_tecnico == "fallo_proveedor":
        detalle = "no se pudo transcribir el dictado; el audio quedó guardado para reintentar"
        return _manual(503, detalle, **base)
    if resultado.estado_tecnico == "invalida":
        return _manual(502, "la propuesta no cumple el formato; captura la nota a mano", **base)
    return JSONResponse(
        {
            **base,
            "transcripcion": resultado.transcripcion,
            "propuesta": resultado.propuesta,
            "descartado": resultado.descartado,
        }
    )


@router.post(
    "/consultas/{consulta_id}/dictado", dependencies=[Depends(requiere("consulta", "editar"))]
)
def dictar(
    consulta_id: Id,
    db: BaseDatos,
    usuario: UsuarioActual,
    proveedores: ProveedoresActuales,
    almacen: Almacen,
    audio: Annotated[UploadFile, File()],
) -> JSONResponse:
    # Se lee un byte de más: si pasa del máximo se rechaza sin guardar nada.
    contenido = audio.file.read(dictado.MAXIMO_AUDIO_BYTES + 1)
    try:
        with _errores():
            preparado = dictado.preparar(db, usuario, consulta_id, contenido, proveedores, almacen)
    except _Respuesta as r:
        return r.respuesta
    assert proveedores is not None  # `preparar` ya lo exigió
    return _contestar(db, preparado, proveedores)


@router.post(
    "/dictados/audios/{audio_id}/reintentar",
    dependencies=[Depends(requiere("consulta", "editar"))],
)
def reintentar(
    audio_id: Id,
    db: BaseDatos,
    usuario: UsuarioActual,
    proveedores: ProveedoresActuales,
    almacen: Almacen,
) -> JSONResponse:
    try:
        with _errores():
            preparado = dictado.preparar_reintento(db, usuario, audio_id, proveedores, almacen)
    except _Respuesta as r:
        return r.respuesta
    assert proveedores is not None
    return _contestar(db, preparado, proveedores)


@router.post(
    "/dictados/{solicitud_id}/resolver", dependencies=[Depends(requiere("consulta", "editar"))]
)
def resolver(
    solicitud_id: uuid.UUID, datos: Resolucion, db: BaseDatos, usuario: UsuarioActual
) -> JSONResponse:
    decisiones = {
        seccion: decision.model_dump()
        for seccion in dictado.SECCIONES
        if (decision := getattr(datos, seccion)) is not None
    }
    try:
        with _errores():
            nota, resultado = dictado.resolver(db, usuario, solicitud_id, datos.version, decisiones)
    except _Respuesta as r:
        return r.respuesta
    db.commit()
    return JSONResponse(
        {"resultado": resultado, "version": nota.version if nota else datos.version}
    )

"""Liga de documentos, subida y expediente de documentos (QRX-019; spec 002 U1–U19)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import StringConstraints

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, ip_cliente, requiere
from app.schemas.base import Entrada, Salida
from app.services import almacenamiento, auth, documentos
from app.services.almacenamiento import Almacenamiento, EscanerDeArchivos

router = APIRouter(tags=["documentos"])


def almacen_actual() -> Almacenamiento:
    return almacenamiento.almacen_por_omision()


def escaner_actual() -> EscanerDeArchivos:
    return almacenamiento.escaner_por_omision()


Almacen = Annotated[Almacenamiento, Depends(almacen_actual)]
Escaner = Annotated[EscanerDeArchivos, Depends(escaner_actual)]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _fallar(resultado: documentos.Resultado) -> None:
    if resultado.error:
        cabeceras = (
            {"Retry-After": str(resultado.reintentar_en)} if resultado.reintentar_en else None
        )
        raise HTTPException(resultado.error, resultado.detalle, headers=cabeceras)


async def _leer(archivo: UploadFile) -> bytes:
    """Corta la lectura al pasar el límite (U4): nunca se lee de más."""
    maximo = almacenamiento.MAXIMO_BYTES
    partes: list[bytes] = []
    total = 0
    while trozo := await archivo.read(1024 * 1024):
        total += len(trozo)
        if total > maximo:
            raise HTTPException(413, "el archivo es demasiado grande")
        partes.append(trozo)
    return b"".join(partes)


class Recibido(Entrada):
    estado: str = "recibido"


# --- La liga, para la asistente --------------------------------------------------------------


class LigaCrear(Entrada):
    paciente_id: uuid.UUID


class LigaCreada(Entrada):
    id: uuid.UUID
    token: str
    expira_en: datetime


@router.post("/api/ligas", status_code=201)
def crear_liga(
    datos: LigaCrear,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("liga_documentos", "crear"))],
) -> LigaCreada:
    resultado = documentos.crear_liga(db, quien, datos.paciente_id)
    _fallar(resultado)
    return LigaCreada(
        id=resultado.extra["id"], token=resultado.token, expira_en=resultado.expira_en
    )


@router.post("/api/ligas/{liga_id}/revocar")
def revocar_liga(
    liga_id: uuid.UUID,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("liga_documentos", "editar"))],
) -> Recibido:
    _fallar(documentos.revocar_liga(db, quien, liga_id))
    return Recibido(estado="revocada")


# --- La liga, para el paciente (sin sesión) --------------------------------------------------


class AvisoVigente(Entrada):
    version: int
    texto: str


class LigaVista(Entrada):
    aviso: AvisoVigente
    finalidades: list[str]
    tipos_permitidos: list[str]


@router.get("/api/ligas/{token}")
def ver_liga(token: str, db: BaseDatos) -> LigaVista:
    resultado = documentos.ver_liga(db, token)
    _fallar(resultado)
    aviso = resultado.aviso
    return LigaVista(
        aviso=AvisoVigente(version=aviso.version, texto=aviso.texto),
        finalidades=list(aviso.finalidades),
        tipos_permitidos=list(almacenamiento.TIPOS_PERMITIDOS),
    )


@router.post("/api/ligas/{token}/documentos", status_code=201)
async def subir_por_liga(
    token: str,
    request: Request,
    db: BaseDatos,
    almacen: Almacen,
    escaner: Escaner,
    archivo: Annotated[UploadFile, File()],
    tipo: Annotated[str, Form(max_length=40)],
    aviso_version: Annotated[int | None, Form()] = None,
    finalidades: Annotated[str | None, Form(max_length=300)] = None,
) -> Recibido:
    contenido = await _leer(archivo)
    # U11: al paciente solo se le responde «recibido» o el motivo del rechazo.
    resultado = documentos.subir_por_liga(
        db,
        ip_cliente(request),
        token,
        contenido,
        tipo,
        aviso_version,
        finalidades,
        almacen,
        escaner,
    )
    _fallar(resultado)
    return Recibido()


# --- Documentos, para el consultorio ---------------------------------------------------------


class DocumentoLeer(Salida):
    paciente_id: uuid.UUID
    paciente_nombre: str
    tipo: str
    estado: str
    canal: str
    motivo_rechazo: str | None
    creado_en: datetime


class DocumentoEstado(Salida):
    estado: str
    tipo: str


class Confirmar(Entrada):
    tipo: Annotated[str, StringConstraints(max_length=40)]


class Rechazar(Entrada):
    motivo: Texto


class UrlFirmada(Entrada):
    url: str
    vence_en: int


@router.post(
    "/api/documentos", status_code=201, dependencies=[Depends(requiere("documento", "crear"))]
)
async def subir_del_consultorio(
    db: BaseDatos,
    usuario: UsuarioActual,
    almacen: Almacen,
    escaner: Escaner,
    archivo: Annotated[UploadFile, File()],
    paciente_id: Annotated[uuid.UUID, Form()],
    tipo: Annotated[str, Form(max_length=40)],
) -> Recibido:
    contenido = await _leer(archivo)
    _fallar(
        documentos.subir_del_consultorio(
            db, usuario, paciente_id, contenido, tipo, almacen, escaner
        )
    )
    return Recibido()


@router.get("/api/documentos", dependencies=[Depends(requiere("documento", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    estado: str | None = None,
    paciente_id: uuid.UUID | None = None,
) -> list[DocumentoLeer]:
    return [
        DocumentoLeer(
            id=d.id,
            paciente_id=d.paciente_id,
            paciente_nombre=nombre,
            tipo=d.tipo,
            estado=d.estado,
            canal=d.canal,
            motivo_rechazo=d.motivo_rechazo,
            creado_en=d.creado_en,
        )
        for d, nombre in documentos.listar(db, consultorio, estado, paciente_id)
    ]


@router.post("/api/documentos/{documento_id}/confirmar")
def confirmar(
    documento_id: uuid.UUID,
    datos: Confirmar,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("documento", "editar"))],
) -> DocumentoEstado:
    from app.models.expediente import DOCUMENTO_TIPOS

    if datos.tipo not in DOCUMENTO_TIPOS:
        raise HTTPException(422, "tipo de documento desconocido")
    resultado = documentos.revisar(db, quien, documento_id, datos.tipo, None)
    _fallar(resultado)
    return DocumentoEstado.model_validate(resultado.documento)


@router.post("/api/documentos/{documento_id}/rechazar")
def rechazar(
    documento_id: uuid.UUID,
    datos: Rechazar,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("documento", "editar"))],
) -> DocumentoEstado:
    resultado = documentos.revisar(db, quien, documento_id, None, datos.motivo)
    _fallar(resultado)
    return DocumentoEstado.model_validate(resultado.documento)


@router.get(
    "/api/documentos/{documento_id}/url", dependencies=[Depends(requiere("documento", "leer"))]
)
def url_firmada(
    documento_id: uuid.UUID, db: BaseDatos, consultorio: ConsultorioActual
) -> UrlFirmada:
    resultado = documentos.entregable(db, consultorio, documento_id)
    _fallar(resultado)
    archivo_id = resultado.extra["archivo_id"]
    vence, firma = almacenamiento.firmar(archivo_id)
    return UrlFirmada(url=f"/api/archivos/{archivo_id}?vence={vence}&firma={firma}", vence_en=vence)


@router.get("/api/archivos/{archivo_id}", dependencies=[Depends(requiere("documento", "leer"))])
def descargar(
    archivo_id: uuid.UUID,
    vence: int,
    firma: str,
    db: BaseDatos,
    usuario: UsuarioActual,
    almacen: Almacen,
) -> Response:
    # U13: firma vencida, alterada o de otro archivo: 403 sin decir si el archivo existe.
    if not almacenamiento.firma_valida(archivo_id, vence, firma):
        raise HTTPException(403, "el enlace venció o no es válido")
    abierto = documentos.abrir_archivo(db, usuario, archivo_id, almacen)
    if abierto is None:
        raise HTTPException(404, "no encontrado")
    archivo, contenido = abierto
    return Response(
        contenido,
        media_type=archivo.tipo_detectado,
        headers={
            "Content-Disposition": 'attachment; filename="documento"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, no-store",
        },
    )

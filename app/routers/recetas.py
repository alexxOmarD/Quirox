"""Recetas en PDF con receta frecuente (QRX-017, spec 002 X1 a X11)."""

import functools
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import JSONResponse
from pydantic import Field, StringConstraints

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, requiere
from app.models.expediente import Receta, RecetaMedicamento
from app.schemas.base import Entrada, Id, Salida
from app.services import pdf, recetas

router = APIRouter(prefix="/api", tags=["recetas"])


def _campo(maximo: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=maximo)]


class MedicamentoEntrada(Entrada):
    """X2: los seis datos, todos obligatorios (RIS arts. 29–30)."""

    generico: _campo(200)
    presentacion: _campo(200)
    dosis: _campo(100)
    via: _campo(60)
    frecuencia: _campo(100)
    duracion: _campo(100)


Medicamentos = Annotated[list[MedicamentoEntrada], Field(min_length=1, max_length=30)]


class RecetaCrear(Entrada):
    consulta_id: Id
    medicamentos: Medicamentos


class Cancelacion(Entrada):
    motivo: _campo(500)


class FrecuenteEntrada(Entrada):
    nombre: _campo(120)
    medicamentos: Medicamentos


class FrecuenteLeer(Salida):
    nombre: str
    medicamentos: list[dict]


class RecetaResumen(Salida):
    folio: str
    consulta_id: Id
    estado: str
    emitida_en: datetime
    paciente_nombre: str


class RecetaDetalle(RecetaResumen):
    cancelada_en: datetime | None
    motivo_cancelacion: str | None
    emisor: dict
    medicamentos: list[dict]


def _resumen(receta: Receta) -> RecetaResumen:
    return RecetaResumen(
        id=receta.id, folio=receta.folio, consulta_id=receta.consulta_id, estado=receta.estado,
        emitida_en=receta.emitida_en, paciente_nombre=receta.copia_paciente["nombre"],
    )  # fmt: skip


def _detalle(receta: Receta, renglones: list[RecetaMedicamento]) -> RecetaDetalle:
    return RecetaDetalle(
        **_resumen(receta).model_dump(), cancelada_en=receta.cancelada_en,
        motivo_cancelacion=receta.motivo_cancelacion, emisor=receta.copia_emisor,
        medicamentos=[{c: getattr(m, c) for c in recetas.CAMPOS} for m in renglones],
    )  # fmt: skip


class _Respuesta(Exception):
    def __init__(self, respuesta: JSONResponse):
        self.respuesta = respuesta


def _json(estado: int, detalle: str, **extra: object) -> _Respuesta:
    return _Respuesta(JSONResponse({"detail": detalle, **extra}, estado))


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except recetas.NoEncontrada:
        raise _json(404, "no encontrado") from None
    except recetas.NoEsAutor:
        raise _json(403, "solo quien la escribió puede hacerlo") from None
    except recetas.ConsultaDescartada:
        raise _json(409, "la consulta fue descartada") from None
    except recetas.LlaveReutilizada:
        raise _json(409, "esa Idempotency-Key ya se usó en otra petición") from None
    except recetas.YaCancelada:
        raise _json(409, "la receta ya está cancelada") from None
    except recetas.NombreRepetido:
        raise _json(409, "ya tienes una receta frecuente con ese nombre") from None
    except pdf.PdfFallido:
        raise _json(503, "no se pudo generar el PDF") from None
    except recetas.FaltanDatos as error:
        raise _json(422, "faltan datos de quien prescribe", faltan=error.faltan) from None


def _atender(funcion):
    """Convierte la excepción de `_errores` en su respuesta; las rutas quedan en un solo `try`."""

    @functools.wraps(funcion)
    def interior(*args, **kwargs):
        try:
            with _errores():
                return funcion(*args, **kwargs)
        except _Respuesta as r:
            return r.respuesta

    return interior


# --- Recetas ------------------------------------------------------------------------------------


@router.post("/recetas/vista-previa", dependencies=[Depends(requiere("receta", "crear"))])
@_atender
def vista_previa(datos: RecetaCrear, db: BaseDatos, usuario: UsuarioActual):
    return recetas.vista_previa(
        db, usuario, datos.consulta_id, [m.model_dump() for m in datos.medicamentos]
    )


@router.post("/recetas", status_code=201, dependencies=[Depends(requiere("receta", "crear"))])
@_atender
def emitir(
    datos: RecetaCrear,
    db: BaseDatos,
    usuario: UsuarioActual,
    llave: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Con `Idempotency-Key` (un UUID), repetir la petición devuelve la receta ya emitida (200)."""
    try:
        clave = uuid.UUID(llave) if llave is not None else None
    except ValueError:
        return JSONResponse({"detail": "la Idempotency-Key debe ser un UUID"}, 400)
    receta, renglones, nueva = recetas.emitir(
        db, usuario, datos.consulta_id, [m.model_dump() for m in datos.medicamentos], clave
    )
    respuesta = _detalle(receta, renglones)
    db.commit()
    return JSONResponse(respuesta.model_dump(mode="json"), 201 if nueva else 200)


@router.get("/recetas", dependencies=[Depends(requiere("receta", "leer"))])
def listar(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    consulta_id: Id | None = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[RecetaResumen]:
    return [_resumen(r) for r in recetas.listar(db, consultorio, consulta_id, limite)]


@router.get("/recetas/{receta_id}", dependencies=[Depends(requiere("receta", "leer"))])
@_atender
def leer(receta_id: uuid.UUID, db: BaseDatos, consultorio: ConsultorioActual):
    receta, renglones = recetas.leer(db, consultorio, receta_id)
    return JSONResponse(_detalle(receta, renglones).model_dump(mode="json"))


@router.get("/recetas/{receta_id}/pdf", dependencies=[Depends(requiere("receta", "leer"))])
@_atender
def descargar(receta_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    receta, contenido = recetas.pdf_de(db, usuario, receta_id)
    db.commit()
    return Response(
        contenido,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="receta-{receta.folio}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox",
        },
    )


@router.post("/recetas/{receta_id}/cancelar", dependencies=[Depends(requiere("receta", "editar"))])
@_atender
def cancelar(receta_id: uuid.UUID, datos: Cancelacion, db: BaseDatos, usuario: UsuarioActual):
    receta = recetas.cancelar(db, usuario, receta_id, datos.motivo)
    respuesta = _resumen(receta)
    db.commit()
    return JSONResponse(respuesta.model_dump(mode="json"))


# --- Recetas frecuentes -------------------------------------------------------------------------


@router.get("/recetas-frecuentes", dependencies=[Depends(requiere("receta", "leer"))])
def frecuentes(db: BaseDatos, usuario: UsuarioActual) -> list[FrecuenteLeer]:
    return [FrecuenteLeer.model_validate(f) for f in recetas.frecuentes(db, usuario)]


@router.post(
    "/recetas-frecuentes", status_code=201, dependencies=[Depends(requiere("receta", "crear"))]
)
@_atender
def crear_frecuente(datos: FrecuenteEntrada, db: BaseDatos, usuario: UsuarioActual):
    frecuente = recetas.crear_frecuente(
        db, usuario, datos.nombre, [m.model_dump() for m in datos.medicamentos]
    )
    respuesta = FrecuenteLeer.model_validate(frecuente)
    db.commit()
    return JSONResponse(respuesta.model_dump(mode="json"), 201)


@router.get(
    "/recetas-frecuentes/{frecuente_id}", dependencies=[Depends(requiere("receta", "leer"))]
)
@_atender
def leer_frecuente(frecuente_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    frecuente = recetas.leer_frecuente(db, usuario, frecuente_id)
    return JSONResponse(FrecuenteLeer.model_validate(frecuente).model_dump(mode="json"))


@router.put(
    "/recetas-frecuentes/{frecuente_id}", dependencies=[Depends(requiere("receta", "editar"))]
)
@_atender
def actualizar_frecuente(
    frecuente_id: uuid.UUID, datos: FrecuenteEntrada, db: BaseDatos, usuario: UsuarioActual
):
    frecuente = recetas.actualizar_frecuente(
        db, usuario, frecuente_id, datos.nombre, [m.model_dump() for m in datos.medicamentos]
    )
    respuesta = FrecuenteLeer.model_validate(frecuente)
    db.commit()
    return JSONResponse(respuesta.model_dump(mode="json"))


@router.delete(
    "/recetas-frecuentes/{frecuente_id}",
    status_code=204,
    dependencies=[Depends(requiere("receta", "editar"))],
)
@_atender
def borrar_frecuente(frecuente_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    recetas.borrar_frecuente(db, usuario, frecuente_id)
    db.commit()
    return Response(status_code=204)

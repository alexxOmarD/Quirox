"""Nota clínica: captura por secciones, firma y adendas (QRX-015)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import Field, model_validator

from app.deps import BaseDatos, ConsultorioActual, UsuarioActual, requiere
from app.models.expediente import Consulta
from app.schemas.base import Entrada, Id, Salida, Texto
from app.schemas.expediente import (
    AdendaCrear,
    AdendaLeer,
    ConsultaCrear,
    ConsultaLeer,
    SignosVitales,
)
from app.services import consultas

router = APIRouter(prefix="/api/consultas", tags=["consultas"])

Diagnosticos = Annotated[list[Texto], Field(max_length=20)]


def _sin_imc(datos: Any) -> Any:
    """N2: el IMC lo calcula el servidor; el que mande el cliente se ignora."""
    return {k: v for k, v in datos.items() if k != "imc"} if isinstance(datos, dict) else datos


class SignosCaptura(SignosVitales):
    """{rangos plausibles} de la spec 002: atajan errores de dedo, no son criterio clínico."""

    ta_sistolica: int | None = Field(default=None, ge=50, le=300)
    ta_diastolica: int | None = Field(default=None, ge=20, le=200)
    fc: int | None = Field(default=None, ge=20, le=300)
    fr: int | None = Field(default=None, ge=4, le=80)
    temperatura: Decimal | None = Field(default=None, ge=30, le=45, decimal_places=1)
    spo2: int | None = Field(default=None, ge=50, le=100)
    peso_kg: Decimal | None = Field(default=None, ge=Decimal("0.5"), le=400, decimal_places=2)
    talla_cm: Decimal | None = Field(default=None, ge=30, le=250, decimal_places=1)

    _quitar_imc = model_validator(mode="before")(_sin_imc)


class NotaCrear(ConsultaCrear):
    signos_vitales: SignosCaptura = SignosCaptura()
    diagnosticos: Diagnosticos = Field(default_factory=list)

    _quitar_imc = model_validator(mode="before")(_sin_imc)


class NotaGuardar(Entrada):
    """Solo cambia lo que se manda; `null` vacía una sección o un signo."""

    version: int
    signos_vitales: SignosCaptura = SignosCaptura()
    observaciones: Texto | None = None
    exploracion: Texto | None = None
    diagnosticos: Diagnosticos = Field(default_factory=list)
    plan: Texto | None = None

    _quitar_imc = model_validator(mode="before")(_sin_imc)


class Firmar(Entrada):
    # La versión que el médico tiene a la vista: si ya cambió, no se firma a ciegas.
    version: int | None = None


class AdendaConAutor(AdendaLeer):
    autor_nombre: str


class NotaLeer(ConsultaLeer):
    paciente_nombre: str
    medico_nombre: str
    creada_en: datetime
    adendas: list[AdendaConAutor]


class NotaResumen(Salida):
    paciente_id: Id
    paciente_nombre: str
    medico_id: Id
    medico_nombre: str
    estado: str
    diagnosticos: list[str]
    creada_en: datetime
    firmada_en: datetime | None


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except consultas.NoEncontrada:
        raise HTTPException(404, "no encontrado") from None
    except consultas.NoEsAutor:
        raise HTTPException(403, "solo quien escribió la nota puede cambiarla o firmarla") from None
    except consultas.YaCerrada:
        raise HTTPException(409, "la nota ya no es un borrador") from None
    except consultas.VersionVieja:
        raise HTTPException(409, "la nota cambió desde que la abriste") from None
    except consultas.SinFirmar:
        raise HTTPException(409, "la adenda exige una nota firmada") from None


def _nota(db: BaseDatos, consulta: Consulta) -> NotaLeer:
    _, paciente, medico = consultas.leer(db, consulta.consultorio_id, consulta.id)
    campos = {c: getattr(consulta, c) for c in ConsultaLeer.model_fields if c != "adendas"}
    adendas = [
        AdendaConAutor(**AdendaLeer.model_validate(a).model_dump(), autor_nombre=autor)
        for a, autor in consultas.adendas_de(db, consulta)
    ]
    return NotaLeer(
        **campos, adendas=adendas, paciente_nombre=paciente, medico_nombre=medico,
        creada_en=consulta.creada_en,
    )  # fmt: skip


def _partes(datos: NotaCrear | NotaGuardar) -> tuple[dict, dict]:
    """Lo que vino en la petición, separado en signos vitales y secciones."""
    enviado = datos.model_dump(exclude_unset=True)
    signos = enviado.get("signos_vitales", {})
    return signos, {s: enviado[s] for s in consultas.SECCIONES if s in enviado}


@router.post("", status_code=201, dependencies=[Depends(requiere("consulta", "crear"))])
def crear(datos: NotaCrear, db: BaseDatos, usuario: UsuarioActual) -> NotaLeer:
    with _errores():
        nota = consultas.crear(db, usuario, datos.paciente_id, datos.cita_id, *_partes(datos))
    respuesta = _nota(db, nota)
    db.commit()
    return respuesta


@router.get("", dependencies=[Depends(requiere("consulta", "leer"))])
def historial(
    db: BaseDatos,
    consultorio: ConsultorioActual,
    paciente_id: Id | None = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[NotaResumen]:
    return [
        NotaResumen(
            id=c.id, paciente_id=c.paciente_id, paciente_nombre=paciente, medico_id=c.medico_id,
            medico_nombre=medico, estado=c.estado, diagnosticos=c.diagnosticos,
            creada_en=c.creada_en, firmada_en=c.firmada_en,
        )
        for c, paciente, medico in consultas.historial(db, consultorio, paciente_id, limite)
    ]  # fmt: skip


@router.get("/{consulta_id}", dependencies=[Depends(requiere("consulta", "leer"))])
def leer(consulta_id: Id, db: BaseDatos, consultorio: ConsultorioActual) -> NotaLeer:
    with _errores():
        nota, _, _ = consultas.leer(db, consultorio, consulta_id)
    return _nota(db, nota)


@router.patch("/{consulta_id}", dependencies=[Depends(requiere("consulta", "editar"))])
def guardar(consulta_id: Id, datos: NotaGuardar, db: BaseDatos, usuario: UsuarioActual) -> NotaLeer:
    with _errores():
        nota = consultas.guardar(db, usuario, consulta_id, datos.version, *_partes(datos))
    respuesta = _nota(db, nota)
    db.commit()
    return respuesta


@router.post(
    "/{consulta_id}/firmar",
    dependencies=[Depends(requiere("consulta_firmar", "crear"))],
    response_model=NotaLeer,
)
def firmar(
    consulta_id: Id, db: BaseDatos, usuario: UsuarioActual, datos: Firmar | None = None
) -> NotaLeer | JSONResponse:
    try:
        with _errores():
            nota = consultas.firmar(db, usuario, consulta_id, datos.version if datos else None)
    except consultas.Incompleta as error:
        cuerpo = {"detail": "faltan secciones para firmar", "faltan": error.faltan}
        return JSONResponse(cuerpo, 422)
    respuesta = _nota(db, nota)
    db.commit()
    return respuesta


@router.post(
    "/{consulta_id}/descartar", dependencies=[Depends(requiere("consulta", "editar"))]
)  # fmt: skip
def descartar(consulta_id: Id, db: BaseDatos, usuario: UsuarioActual) -> NotaLeer:
    with _errores():
        nota = consultas.descartar(db, usuario, consulta_id)
    respuesta = _nota(db, nota)
    db.commit()
    return respuesta


@router.post(
    "/{consulta_id}/adendas",
    status_code=201,
    dependencies=[Depends(requiere("consulta_adenda", "crear"))],
)
def agregar_adenda(
    consulta_id: Id, datos: AdendaCrear, db: BaseDatos, usuario: UsuarioActual
) -> AdendaLeer:
    with _errores():
        adenda = consultas.agregar_adenda(db, usuario, consulta_id, datos.texto)
    respuesta = AdendaLeer.model_validate(adenda)
    db.commit()
    return respuesta

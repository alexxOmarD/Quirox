"""Caja y corte diario por forma de pago (QRX-023, spec 003 §K). Centavos enteros."""

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import Field, StrictInt, StringConstraints

from app.deps import BaseDatos, UsuarioActual, requiere
from app.models.cobros import FORMAS_PAGO
from app.routers.cobros import SinNul, _atender, _nombres
from app.schemas.cobros import (
    CajaAbrir,
    CorteCrear,
    CorteForma,
    CorteFormaLeer,
    CorteLeer,
    PagoLeer,
)
from app.services import caja
from app.services.libro import MONTO_MAXIMO

router = APIRouter(prefix="/api/caja", tags=["caja"])

Monto = Annotated[StrictInt, Field(ge=0, le=MONTO_MAXIMO)]


class Apertura(CajaAbrir):
    fondo_centavos: Monto
    fecha: date | None = None


class Contado(CorteForma):
    contado_centavos: Monto


class Cierre(SinNul, CorteCrear):
    contado: list[Contado] = Field(max_length=len(FORMAS_PAGO))
    nota: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
        | None
    ) = None
    version: str | None = Field(default=None, max_length=40)


class Movimiento(PagoLeer):
    """K9: qué entró o salió, de quién y quién lo recibió."""

    recibido_por_nombre: str
    paciente_nombre: str
    motivo: str | None


class CorteDelDia(CorteLeer):
    hoy: date
    version: str
    formas: list[CorteFormaLeer]
    movimientos: list[Movimiento]
    abierta_en: datetime | None
    abierta_por_nombre: str | None
    cerrado_por_nombre: str | None


def _corte(db: BaseDatos, usuario: UsuarioActual, dia: caja.Dia) -> CorteDelDia:
    nombres, esperado = _nombres(db, usuario), dia.esperado()

    def nombre(quien: uuid.UUID | None) -> str | None:
        return nombres[quien] if quien else None

    def forma(f: str) -> CorteFormaLeer:
        if acta := dia.acta.get(f):
            return CorteFormaLeer(
                forma=f,
                esperado_centavos=acta.esperado_centavos,
                contado_centavos=acta.contado_centavos,
                diferencia_centavos=acta.diferencia_centavos,
            )
        return CorteFormaLeer(forma=f, esperado_centavos=esperado[f])

    apertura, corte = dia.apertura, dia.corte
    return CorteDelDia(
        fecha=dia.fecha,
        hoy=dia.hoy,
        version=dia.version,
        fondo_centavos=dia.fondo,
        formas=[forma(f) for f in FORMAS_PAGO],
        movimientos=[
            Movimiento(
                **PagoLeer.model_validate(p).model_dump(),
                recibido_por_nombre=nombres[p.recibido_por],
                paciente_nombre=dia.pacientes[p.paciente_id],
                motivo=p.motivo,
            )
            for p in dia.pagos
        ],
        abierta_en=apertura.abierta_en if apertura else None,
        abierta_por_nombre=nombre(apertura.abierta_por if apertura else None),
        cerrado_por=corte.cerrado_por if corte else None,
        cerrado_por_nombre=nombre(corte.cerrado_por if corte else None),
        cerrado_en=corte.cerrado_en if corte else None,
        nota=corte.nota if corte else None,
    )


@router.get("/corte", response_model=CorteDelDia, dependencies=[Depends(requiere("caja", "leer"))])
@_atender
def leer_corte(db: BaseDatos, usuario: UsuarioActual, fecha: date | None = None):
    return _corte(db, usuario, caja.consultar(db, usuario, fecha))


@router.post(
    "/apertura",
    status_code=201,
    response_model=CorteDelDia,
    dependencies=[Depends(requiere("caja", "crear"))],
)
@_atender
def abrir_caja(datos: Apertura, db: BaseDatos, usuario: UsuarioActual):
    detalle = _corte(db, usuario, caja.abrir(db, usuario, datos.fondo_centavos, datos.fecha))
    db.commit()
    return detalle


@router.post(
    "/corte",
    status_code=201,
    response_model=CorteDelDia,
    dependencies=[Depends(requiere("caja", "crear"))],
)
@_atender
def cerrar_corte(datos: Cierre, db: BaseDatos, usuario: UsuarioActual):
    contado = [(c.forma, c.contado_centavos) for c in datos.contado]
    dia = caja.cerrar(db, usuario, datos.fecha, contado, datos.nota, datos.version)
    detalle = _corte(db, usuario, dia)
    db.commit()
    return detalle

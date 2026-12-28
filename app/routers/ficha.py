"""La ficha del paciente en línea de tiempo (QRX-026)."""

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.deps import BaseDatos, UsuarioActual, requiere
from app.schemas.base import Id
from app.services import ficha, libro

router = APIRouter(tags=["ficha"])


class EventoDeFicha(BaseModel):
    id: Id
    tipo: Literal[
        "solicitud", "cita", "consulta", "adenda", "receta", "cirugia", "seguro", "documento",
        "factura", "cargo", "pago",
    ]  # fmt: skip
    fecha: datetime
    titulo: str
    detalle: str | None
    estado: str | None
    monto_centavos: int | None
    capturado_por: str | None  # None: no quedó registro, o lo mandó el paciente
    por_el_paciente: bool
    revisado_por: str | None


class PacienteDeFicha(BaseModel):
    id: Id
    nombre: str
    nacimiento: date | None
    telefono: str | None
    alergias: list[str]
    antecedentes: str | None
    aseguradoras: list[str]


class SaldoDeFicha(BaseModel):
    total_centavos: int
    aseguradora_centavos: int
    a_favor_centavos: int  # pagado y todavía sin aplicar a un cargo


class FichaLeer(BaseModel):
    paciente: PacienteDeFicha
    saldo: SaldoDeFicha
    eventos: list[EventoDeFicha]


@router.get(
    "/api/pacientes/{paciente_id}/ficha", dependencies=[Depends(requiere("paciente", "leer"))]
)
def leer(paciente_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual) -> FichaLeer:
    try:
        f = ficha.leer(db, usuario, paciente_id)
    except libro.NoEncontrado:
        raise HTTPException(404, "no encontrado") from None
    p = f.paciente
    return FichaLeer(
        paciente=PacienteDeFicha(
            id=p.id, nombre=p.nombre, nacimiento=p.nacimiento, telefono=p.telefono,
            alergias=p.alergias, antecedentes=p.antecedentes, aseguradoras=f.aseguradoras,
        ),
        saldo=SaldoDeFicha(
            total_centavos=f.saldo_centavos, aseguradora_centavos=f.saldo_aseguradora_centavos,
            a_favor_centavos=f.a_favor_centavos,
        ),
        eventos=[
            EventoDeFicha(
                id=e.id, tipo=e.tipo, fecha=e.fecha, titulo=e.titulo, detalle=e.detalle,
                estado=e.estado, monto_centavos=e.monto_centavos,
                capturado_por=f.nombres.get(e.capturo), por_el_paciente=e.por_el_paciente,
                revisado_por=f.nombres.get(e.reviso),
            )
            for e in f.eventos
        ],
    )  # fmt: skip

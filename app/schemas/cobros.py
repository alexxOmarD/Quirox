"""Spec 003: cargos, pagos, caja, trámites y facturas."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.base import (
    Centavos,
    CentavosPositivos,
    Entrada,
    FormaPago,
    Id,
    Pagador,
    Salida,
    Texto,
)

Modalidad = Literal["pago_directo", "programacion", "reembolso"]
EstadoTramite = Literal[
    "borrador", "documentos_pendientes", "enviado", "en_revision",
    "autorizado", "rechazado", "pagado", "cerrado",
]  # fmt: skip
Componente = Literal["aseguradora", "deducible", "coaseguro", "no_cubierto"]


class LineaCrear(Entrada):
    concepto: Texto
    descripcion_interna: Texto | None = None
    cantidad: int = Field(gt=0, le=1000)
    precio_centavos: Centavos
    responsable: Pagador


class LineaLeer(Salida):
    concepto: str
    descripcion_interna: str | None
    cantidad: int
    precio_centavos: int
    responsable: Pagador
    componente: Componente | None
    revierte_id: Id | None


class CargoCrear(Entrada):
    paciente_id: Id
    origen_tipo: Literal["consulta", "cirugia"]
    origen_id: Id
    lineas: list[LineaCrear] = Field(min_length=1, max_length=50)


class AplicacionLeer(Salida):
    pago_id: Id
    linea_id: Id
    monto_centavos: int
    revierte_id: Id | None


class SaldoResponsable(BaseModel):
    responsable: Pagador
    total_centavos: int
    saldo_centavos: int


class CargoLeer(Salida):
    """Totales y saldos los deriva el servidor del libro (ADR 0006)."""

    paciente_id: Id
    origen_tipo: Literal["consulta", "cirugia"]
    origen_id: Id
    lineas: list[LineaLeer]
    aplicaciones: list[AplicacionLeer]
    total_centavos: int
    saldo_centavos: int
    por_responsable: list[SaldoResponsable]


class AplicacionCrear(Entrada):
    linea_id: Id
    monto_centavos: CentavosPositivos


class PagoCrear(Entrada):
    paciente_id: Id
    pagador: Pagador
    forma: FormaPago
    monto_centavos: CentavosPositivos
    referencia: str | None = Field(default=None, max_length=100)
    comprobante_documento_id: Id | None = None
    aplicaciones: list[AplicacionCrear] | None = None


class PagoLeer(Salida):
    paciente_id: Id
    pagador: Pagador
    forma: FormaPago
    monto_centavos: int
    referencia: str | None
    comprobante_documento_id: Id | None
    fecha_caja: date
    recibido_en: datetime
    recibido_por: Id
    revierte_id: Id | None


class CajaAbrir(Entrada):
    """La fecha la pone el servidor."""

    fondo_centavos: Centavos


class CorteForma(Entrada):
    forma: FormaPago
    contado_centavos: Centavos


class CorteCrear(Entrada):
    fecha: date
    contado: list[CorteForma]
    nota: Texto | None = None


class CorteFormaLeer(Entrada):
    forma: FormaPago
    esperado_centavos: int
    contado_centavos: int | None = None
    diferencia_centavos: int | None = None


class CorteLeer(BaseModel):
    """El día de caja, abierto o cerrado. Lo no contado o no cerrado va en null."""

    fecha: date
    fondo_centavos: int
    formas: list[CorteFormaLeer]
    movimientos: list[PagoLeer]
    cerrado_por: Id | None = None
    cerrado_en: datetime | None = None
    nota: str | None = None


class TramiteCrear(Entrada):
    paciente_id: Id
    caso_id: Id
    aseguradora: Texto
    modalidad: Modalidad


class TramiteHistorialLeer(Salida):
    de: EstadoTramite | None
    a: EstadoTramite
    por: Id
    en: datetime
    nota: str | None
    datos: dict


class TramiteLeer(Salida):
    paciente_id: Id
    caso_id: Id
    aseguradora: str
    modalidad: Modalidad
    estado: EstadoTramite
    folio: str | None
    cargo_id: Id | None
    autorizado_centavos: int | None
    deducible_centavos: int | None
    coaseguro_centavos: int | None
    aseguradora_paga_centavos: int | None
    paciente_paga_centavos: int | None
    version: int
    historial: list[TramiteHistorialLeer]


class PerfilFiscalCrear(Entrada):
    paciente_id: Id
    rfc: Texto
    razon_social: Texto
    cp: str = Field(pattern=r"^\d{5}$")
    regimen: Texto
    uso_cfdi: Texto
    constancia_fecha: date | None = None
    documento_id: Id | None = None


class PerfilFiscalLeer(PerfilFiscalCrear, Salida):
    pass


class FacturaLeer(Salida):
    paciente_id: Id
    cargo_id: Id | None
    uuid_fiscal: Id
    total_centavos: int
    forma_pago: str
    rfc_receptor: str
    xml_archivo_id: Id
    pdf_archivo_id: Id | None

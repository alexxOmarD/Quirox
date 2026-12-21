"""Spec 003: libro de cargos y pagos, caja, trámites y facturas. Dinero en centavos."""

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Centavos, DeConsultorio, ahora, check, fk, tabla, valores

PAGADORES = ("paciente", "aseguradora")
FORMAS_PAGO = ("efectivo", "tarjeta", "transferencia", "cheque")
COMPONENTES = ("aseguradora", "deducible", "coaseguro", "no_cubierto")
MODALIDADES = ("pago_directo", "programacion", "reembolso")
TRAMITE_ESTADOS = (
    "borrador",
    "documentos_pendientes",
    "enviado",
    "en_revision",
    "autorizado",
    "rechazado",
    "pagado",
    "cerrado",
)


class Cargo(DeConsultorio):
    __tablename__ = "cargos"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("creado_por", "usuarios"),
        valores("origen_tipo", "consulta", "cirugia"),
    )

    paciente_id: Mapped[uuid.UUID]
    origen_tipo: Mapped[str]
    origen_id: Mapped[uuid.UUID]
    creado_por: Mapped[uuid.UUID]
    creado_en: Mapped[datetime] = ahora()


class LineaCargo(DeConsultorio):
    __tablename__ = "lineas_cargo"
    __table_args__ = tabla(
        fk("cargo_id", "cargos"),
        fk("revierte_id", "lineas_cargo"),
        fk("creada_por", "usuarios"),
        UniqueConstraint("consultorio_id", "revierte_id"),
        valores("responsable", *PAGADORES),
        valores("componente", *COMPONENTES),
        check("precio", "precio_centavos >= 0"),
        check(
            "signo",
            "(revierte_id IS NULL AND cantidad > 0) OR "
            "(revierte_id IS NOT NULL AND cantidad < 0 AND motivo IS NOT NULL)",
        ),
    )

    cargo_id: Mapped[uuid.UUID]
    posicion: Mapped[int]
    concepto: Mapped[str]
    descripcion_interna: Mapped[str | None]
    cantidad: Mapped[int]
    precio_centavos: Mapped[int] = mapped_column(Centavos)
    responsable: Mapped[str]
    componente: Mapped[str | None]
    revierte_id: Mapped[uuid.UUID | None]
    motivo: Mapped[str | None]
    creada_por: Mapped[uuid.UUID]
    creada_en: Mapped[datetime] = ahora()


class Pago(DeConsultorio):
    __tablename__ = "pagos"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("comprobante_documento_id", "documentos"),
        fk("recibido_por", "usuarios"),
        fk("revierte_id", "pagos"),
        UniqueConstraint("consultorio_id", "revierte_id"),
        valores("pagador", *PAGADORES),
        valores("forma", *FORMAS_PAGO),
        check(
            "signo",
            "(revierte_id IS NULL AND monto_centavos > 0) OR "
            "(revierte_id IS NOT NULL AND monto_centavos < 0 AND motivo IS NOT NULL)",
        ),
        Index(None, "consultorio_id", "fecha_caja", "forma"),
        Index(None, "consultorio_id", "paciente_id", "forma", "referencia_norm"),
    )

    paciente_id: Mapped[uuid.UUID]
    pagador: Mapped[str]
    forma: Mapped[str]
    monto_centavos: Mapped[int] = mapped_column(Centavos)
    referencia: Mapped[str | None]
    referencia_norm: Mapped[str | None]
    comprobante_documento_id: Mapped[uuid.UUID | None]
    fecha_caja: Mapped[date]
    recibido_por: Mapped[uuid.UUID]
    recibido_en: Mapped[datetime] = ahora()
    revierte_id: Mapped[uuid.UUID | None]
    motivo: Mapped[str | None]


class Aplicacion(DeConsultorio):
    __tablename__ = "aplicaciones"
    __table_args__ = tabla(
        fk("pago_id", "pagos"),
        fk("linea_id", "lineas_cargo"),
        fk("revierte_id", "aplicaciones"),
        fk("creada_por", "usuarios"),
        UniqueConstraint("consultorio_id", "revierte_id"),
        check(
            "signo",
            "monto_centavos <> 0 AND (monto_centavos > 0 OR revierte_id IS NOT NULL)",
        ),
        Index(None, "linea_id"),
        Index(None, "pago_id"),
    )

    pago_id: Mapped[uuid.UUID]
    linea_id: Mapped[uuid.UUID]
    monto_centavos: Mapped[int] = mapped_column(Centavos)
    revierte_id: Mapped[uuid.UUID | None]
    creada_por: Mapped[uuid.UUID]
    creada_en: Mapped[datetime] = ahora()


class LlaveIdempotencia(DeConsultorio):
    __tablename__ = "llaves_idempotencia"
    __table_args__ = tabla(
        UniqueConstraint("consultorio_id", "llave"), fk("usuario_id", "usuarios")
    )

    llave: Mapped[str]
    usuario_id: Mapped[uuid.UUID]
    operacion: Mapped[str]
    huella: Mapped[str]
    recurso_id: Mapped[uuid.UUID]
    creada_en: Mapped[datetime] = ahora()


class CajaApertura(DeConsultorio):
    __tablename__ = "cajas_aperturas"
    __table_args__ = tabla(
        UniqueConstraint("consultorio_id", "fecha"),
        fk("abierta_por", "usuarios"),
        check("fondo", "fondo_centavos >= 0"),
    )

    fecha: Mapped[date]
    fondo_centavos: Mapped[int] = mapped_column(Centavos)
    abierta_por: Mapped[uuid.UUID]
    abierta_en: Mapped[datetime] = ahora()


class Corte(DeConsultorio):
    __tablename__ = "cortes"
    __table_args__ = tabla(
        UniqueConstraint("consultorio_id", "fecha"), fk("cerrado_por", "usuarios")
    )

    fecha: Mapped[date]
    cerrado_por: Mapped[uuid.UUID]
    cerrado_en: Mapped[datetime] = ahora()
    nota: Mapped[str | None]


class CorteForma(DeConsultorio):
    __tablename__ = "cortes_formas"
    __table_args__ = tabla(
        fk("corte_id", "cortes"),
        UniqueConstraint("consultorio_id", "corte_id", "forma"),
        valores("forma", *FORMAS_PAGO),
        check("contado", "contado_centavos >= 0"),
        check("diferencia", "diferencia_centavos = contado_centavos - esperado_centavos"),
    )

    corte_id: Mapped[uuid.UUID]
    forma: Mapped[str]
    esperado_centavos: Mapped[int] = mapped_column(Centavos)
    contado_centavos: Mapped[int] = mapped_column(Centavos)
    diferencia_centavos: Mapped[int] = mapped_column(Centavos)


class Tramite(DeConsultorio):
    __tablename__ = "tramites"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("caso_id", "casos"),
        fk("cargo_id", "cargos"),
        UniqueConstraint("consultorio_id", "cargo_id"),
        valores("modalidad", *MODALIDADES),
        valores("estado", *TRAMITE_ESTADOS),
        valores("coaseguro_modo", "monto", "pb"),
        check("coaseguro_pb_rango", "coaseguro_pb BETWEEN 0 AND 10000"),
        check(
            "montos",
            "autorizado_centavos >= 0 AND deducible_centavos >= 0 AND "
            "coaseguro_tope_centavos >= 0 AND coaseguro_centavos >= 0 AND "
            "aseguradora_paga_centavos >= 0 AND paciente_paga_centavos >= 0",
        ),
    )

    paciente_id: Mapped[uuid.UUID]
    caso_id: Mapped[uuid.UUID]
    aseguradora: Mapped[str]
    modalidad: Mapped[str]
    estado: Mapped[str] = mapped_column(server_default="borrador")
    estado_desde: Mapped[datetime] = ahora()
    folio: Mapped[str | None]
    cargo_id: Mapped[uuid.UUID | None]
    autorizado_centavos: Mapped[int | None] = mapped_column(Centavos)
    deducible_centavos: Mapped[int | None] = mapped_column(Centavos)
    coaseguro_modo: Mapped[str | None]
    coaseguro_pb: Mapped[int | None]
    coaseguro_tope_centavos: Mapped[int | None] = mapped_column(Centavos)
    coaseguro_centavos: Mapped[int | None] = mapped_column(Centavos)
    aseguradora_paga_centavos: Mapped[int | None] = mapped_column(Centavos)
    paciente_paga_centavos: Mapped[int | None] = mapped_column(Centavos)
    version: Mapped[int] = mapped_column(server_default=text("1"))


class TramiteHistorial(DeConsultorio):
    __tablename__ = "tramite_historial"
    __table_args__ = tabla(fk("tramite_id", "tramites"), fk("por", "usuarios"))

    tramite_id: Mapped[uuid.UUID]
    de: Mapped[str | None]
    a: Mapped[str]
    por: Mapped[uuid.UUID]
    en: Mapped[datetime] = ahora()
    nota: Mapped[str | None]
    datos: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'"))


class PerfilFiscal(DeConsultorio):
    __tablename__ = "perfiles_fiscales"
    __table_args__ = tabla(fk("paciente_id", "pacientes"), fk("documento_id", "documentos"))

    paciente_id: Mapped[uuid.UUID]
    rfc: Mapped[str]
    razon_social: Mapped[str]
    cp: Mapped[str]
    regimen: Mapped[str]
    uso_cfdi: Mapped[str]
    constancia_fecha: Mapped[date | None]
    documento_id: Mapped[uuid.UUID | None]


class Factura(DeConsultorio):
    __tablename__ = "facturas"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("cargo_id", "cargos"),
        fk("xml_archivo_id", "archivos"),
        fk("pdf_archivo_id", "archivos"),
        UniqueConstraint("consultorio_id", "uuid_fiscal"),
        check("total", "total_centavos >= 0"),
    )

    paciente_id: Mapped[uuid.UUID]
    cargo_id: Mapped[uuid.UUID | None]
    uuid_fiscal: Mapped[uuid.UUID]
    total_centavos: Mapped[int] = mapped_column(BigInteger)
    forma_pago: Mapped[str]
    rfc_receptor: Mapped[str]
    xml_archivo_id: Mapped[uuid.UUID]
    pdf_archivo_id: Mapped[uuid.UUID | None]
    creada_en: Mapped[datetime] = ahora()

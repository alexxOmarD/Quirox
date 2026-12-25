"""Spec 002: consulta, receta, archivos, documentos, consentimiento y propuestas de IA."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Identity,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import DeConsultorio, ahora, check, fk, tabla, valores

CONSULTA_ESTADOS = ("borrador", "firmada", "descartada")
RECETA_ESTADOS = ("emitida", "cancelada")
DOCUMENTO_TIPOS = (
    "poliza",
    "constancia_fiscal",
    "identificacion",
    "estudio",
    "consentimiento",
    "otro",
)
SIGNOS_VITALES = (
    "ta_sistolica", "ta_diastolica", "fc", "fr", "temperatura", "spo2", "peso_kg", "talla_cm",
)  # fmt: skip
MEDICAMENTO_CAMPOS = ("generico", "presentacion", "dosis", "via", "frecuencia", "duracion")


class Consulta(DeConsultorio):
    __tablename__ = "consultas"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("medico_id", "usuarios"),
        fk("cita_id", "citas"),
        fk("firmada_por", "usuarios"),
        valores("estado", *CONSULTA_ESTADOS),
        check(
            "firma_completa",
            "(estado = 'firmada') = (firmada_en IS NOT NULL) AND "
            "(estado = 'firmada') = (firmada_por IS NOT NULL) AND "
            "(estado = 'firmada') = (huella_sha256 IS NOT NULL)",
        ),
    )

    paciente_id: Mapped[uuid.UUID]
    medico_id: Mapped[uuid.UUID]
    cita_id: Mapped[uuid.UUID | None]
    estado: Mapped[str] = mapped_column(server_default="borrador")
    version: Mapped[int] = mapped_column(server_default=text("1"))
    ta_sistolica: Mapped[int | None] = mapped_column(SmallInteger)
    ta_diastolica: Mapped[int | None] = mapped_column(SmallInteger)
    fc: Mapped[int | None] = mapped_column(SmallInteger)
    fr: Mapped[int | None] = mapped_column(SmallInteger)
    temperatura: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    spo2: Mapped[int | None] = mapped_column(SmallInteger)
    peso_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    talla_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    imc: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    observaciones: Mapped[str | None]
    exploracion: Mapped[str | None]
    diagnosticos: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    plan: Mapped[str | None]
    firmada_en: Mapped[datetime | None]
    firmada_por: Mapped[uuid.UUID | None]
    huella_sha256: Mapped[str | None]
    creada_en: Mapped[datetime] = ahora()

    @property
    def signos_vitales(self) -> dict:
        """Agrupa las columnas como las pide el contrato (`ConsultaLeer`)."""
        return {campo: getattr(self, campo) for campo in SIGNOS_VITALES}


class Adenda(DeConsultorio):
    __tablename__ = "adendas"
    __table_args__ = tabla(fk("consulta_id", "consultas"), fk("autor_id", "usuarios"))

    consulta_id: Mapped[uuid.UUID]
    autor_id: Mapped[uuid.UUID]
    texto: Mapped[str]
    creada_en: Mapped[datetime] = ahora()


class Receta(DeConsultorio):
    __tablename__ = "recetas"
    __table_args__ = tabla(
        UniqueConstraint("consultorio_id", "folio"),
        fk("consulta_id", "consultas"),
        fk("paciente_id", "pacientes"),
        fk("medico_id", "usuarios"),
        valores("estado", *RECETA_ESTADOS),
    )

    folio: Mapped[str]
    consulta_id: Mapped[uuid.UUID]
    paciente_id: Mapped[uuid.UUID]
    medico_id: Mapped[uuid.UUID]
    estado: Mapped[str] = mapped_column(server_default="emitida")
    emitida_en: Mapped[datetime] = ahora()
    cancelada_en: Mapped[datetime | None]
    motivo_cancelacion: Mapped[str | None]
    copia_emisor: Mapped[dict] = mapped_column(JSONB)
    copia_paciente: Mapped[dict] = mapped_column(JSONB)


class RecetaMedicamento(DeConsultorio):
    __tablename__ = "receta_medicamentos"
    __table_args__ = tabla(
        fk("receta_id", "recetas"),
        UniqueConstraint("consultorio_id", "receta_id", "orden"),
        *[check(c, f"btrim({c}) <> ''") for c in MEDICAMENTO_CAMPOS],
    )

    receta_id: Mapped[uuid.UUID]
    orden: Mapped[int]
    generico: Mapped[str]
    presentacion: Mapped[str]
    dosis: Mapped[str]
    via: Mapped[str]
    frecuencia: Mapped[str]
    duracion: Mapped[str]


class RecetaFrecuente(DeConsultorio):
    __tablename__ = "recetas_frecuentes"
    __table_args__ = tabla(
        fk("medico_id", "usuarios"), UniqueConstraint("consultorio_id", "medico_id", "nombre")
    )

    medico_id: Mapped[uuid.UUID]
    nombre: Mapped[str]
    medicamentos: Mapped[list] = mapped_column(JSONB)


class Archivo(DeConsultorio):
    __tablename__ = "archivos"
    __table_args__ = tabla(
        valores("escaneo", "pendiente", "limpio", "infectado"),
        check("tamano", "tamano_bytes >= 0"),
    )

    clave_almacen: Mapped[str] = mapped_column(unique=True)
    tamano_bytes: Mapped[int] = mapped_column(BigInteger)
    tipo_detectado: Mapped[str]
    sha256: Mapped[str]
    nombre_original: Mapped[str | None]
    escaneo: Mapped[str] = mapped_column(server_default="pendiente")
    escaneado_en: Mapped[datetime | None]
    borrado_en: Mapped[datetime | None]
    creado_en: Mapped[datetime] = ahora()


class Documento(DeConsultorio):
    __tablename__ = "documentos"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("archivo_id", "archivos"),
        fk("liga_id", "ligas_documentos"),
        fk("revisado_por", "usuarios"),
        valores("tipo", *DOCUMENTO_TIPOS),
        valores("direccion", "enviado", "recibido"),
        valores("estado", "por revisar", "confirmado", "rechazado"),
        valores("canal", "liga", "consultorio"),
    )

    paciente_id: Mapped[uuid.UUID]
    archivo_id: Mapped[uuid.UUID]
    tipo: Mapped[str]
    direccion: Mapped[str]
    estado: Mapped[str] = mapped_column(server_default="por revisar")
    canal: Mapped[str]
    liga_id: Mapped[uuid.UUID | None]
    revisado_por: Mapped[uuid.UUID | None]
    revisado_en: Mapped[datetime | None]
    motivo_rechazo: Mapped[str | None]
    creado_en: Mapped[datetime] = ahora()


class AudioDictado(DeConsultorio):
    __tablename__ = "audios_dictado"
    __table_args__ = tabla(
        fk("consulta_id", "consultas"),
        fk("archivo_id", "archivos"),
        valores("estado", "procesado", "pendiente de reintento", "borrado"),
    )

    consulta_id: Mapped[uuid.UUID]
    archivo_id: Mapped[uuid.UUID]
    estado: Mapped[str]
    creado_en: Mapped[datetime] = ahora()


class AvisoPrivacidad(DeConsultorio):
    __tablename__ = "avisos_privacidad"
    __table_args__ = tabla(UniqueConstraint("consultorio_id", "version"))

    version: Mapped[int]
    texto: Mapped[str]
    finalidades: Mapped[list] = mapped_column(JSONB)
    vigente_desde: Mapped[datetime] = ahora()


class Consentimiento(DeConsultorio):
    __tablename__ = "consentimientos"
    __table_args__ = tabla(
        UniqueConstraint("consultorio_id", "liga_id"),
        fk("paciente_id", "pacientes"),
        fk("solicitud_id", "solicitudes"),
        fk("aviso_id", "avisos_privacidad"),
        fk("liga_id", "ligas_documentos"),
        fk("evidencia_documento_id", "documentos"),
        fk("registrado_por", "usuarios"),
        valores("tipo", "otorgamiento", "revocacion"),
        valores("medio", "formulario", "liga", "presencial"),
        check("titular", "paciente_id IS NOT NULL OR solicitud_id IS NOT NULL"),
        check("aviso", "tipo = 'revocacion' OR aviso_id IS NOT NULL"),
    )

    secuencia: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    tipo: Mapped[str]
    paciente_id: Mapped[uuid.UUID | None]
    solicitud_id: Mapped[uuid.UUID | None]
    aviso_id: Mapped[uuid.UUID | None]
    decisiones: Mapped[dict] = mapped_column(JSONB)
    medio: Mapped[str]
    liga_id: Mapped[uuid.UUID | None]
    evidencia_documento_id: Mapped[uuid.UUID | None]
    registrado_en: Mapped[datetime] = ahora()
    registrado_por: Mapped[uuid.UUID | None]


class SolicitudIA(DeConsultorio):
    """Propuesta de IA. Contiene datos de salud: nunca va a logs."""

    __tablename__ = "solicitudes_ia"
    __table_args__ = tabla(
        fk("usuario_id", "usuarios"),
        fk("resuelta_por", "usuarios"),
        fk("cerrada_por_solicitud_id", "solicitudes_ia"),
        valores("funcion", "dictado_nota", "extraccion_documento"),
        valores("estado_tecnico", "ok", "invalida", "fallo_proveedor"),
        valores("resultado", "aceptada", "editada", "descartada"),
    )

    funcion: Mapped[str]
    usuario_id: Mapped[uuid.UUID]
    recurso_tipo: Mapped[str]
    recurso_id: Mapped[uuid.UUID]
    proveedor: Mapped[str]
    modelo: Mapped[str]
    version_instrucciones: Mapped[str]
    estado_tecnico: Mapped[str]
    entrada_sha256: Mapped[str]
    transcripcion: Mapped[str | None]
    sugerencia: Mapped[dict | None] = mapped_column(JSONB)
    resultado: Mapped[str | None]
    resultado_por_campo: Mapped[dict | None] = mapped_column(JSONB)
    creada_en: Mapped[datetime] = ahora()
    resuelta_en: Mapped[datetime | None]
    resuelta_por: Mapped[uuid.UUID | None]
    cerrada_por_solicitud_id: Mapped[uuid.UUID | None]

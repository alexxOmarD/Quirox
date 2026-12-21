"""Sedes, solicitudes, pacientes, citas, cirugías, notas internas y pendientes."""

import uuid
from datetime import date, datetime

from sqlalchemy import Text, UniqueConstraint, Uuid, column, func, literal_column, text
from sqlalchemy.dialects.postgresql import ARRAY, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import DeConsultorio, ahora, check, fk, tabla, valores

SOLICITUD_ESTADOS = ("nueva", "convertida", "descartada")
CITA_ESTADOS = ("por_confirmar", "confirmada", "atendida", "cancelada")
CASO_ORIGENES = ("programada", "urgencia")
CASO_ESTADOS = ("programado", "realizado", "cancelado")
PENDIENTE_ESTADOS = ("abierto", "hecho", "cancelado")


class Sede(DeConsultorio):
    __tablename__ = "sedes"
    __table_args__ = tabla()

    nombre: Mapped[str]
    domicilio: Mapped[str | None]


class Paciente(DeConsultorio):
    __tablename__ = "pacientes"
    __table_args__ = tabla()

    nombre: Mapped[str]
    nacimiento: Mapped[date | None]
    telefono: Mapped[str | None]
    alergias: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    antecedentes: Mapped[str | None]
    creado_en: Mapped[datetime] = ahora()


class Poliza(DeConsultorio):
    __tablename__ = "polizas"
    __table_args__ = tabla(fk("paciente_id", "pacientes"))

    paciente_id: Mapped[uuid.UUID]
    aseguradora: Mapped[str]
    numero: Mapped[str]
    vigencia_fin: Mapped[date | None]


class Solicitud(DeConsultorio):
    __tablename__ = "solicitudes"
    __table_args__ = tabla(
        UniqueConstraint("consultorio_id", "folio"),
        fk("paciente_id", "pacientes"),
        valores("estado", *SOLICITUD_ESTADOS),
    )

    folio: Mapped[str]
    nombre: Mapped[str]
    telefono: Mapped[str]
    motivo: Mapped[str]
    tipo: Mapped[str]
    aseguradora: Mapped[str | None]
    estado: Mapped[str] = mapped_column(server_default="nueva")
    paciente_id: Mapped[uuid.UUID | None]
    creada_en: Mapped[datetime] = ahora()


class Cita(DeConsultorio):
    __tablename__ = "citas"
    __table_args__ = tabla(
        fk("medico_id", "usuarios"),
        fk("sede_id", "sedes"),
        fk("paciente_id", "pacientes"),
        fk("solicitud_id", "solicitudes"),
        valores("estado", *CITA_ESTADOS),
        check("intervalo", "fin > inicio"),
        # Agenda sin empalmes: [inicio, fin) por médico. Una cita cancelada libera el hueco.
        ExcludeConstraint(
            (column("consultorio_id", Uuid), "="),
            (column("medico_id", Uuid), "="),
            (func.tstzrange(column("inicio"), column("fin"), literal_column("'[)'")), "&&"),
            where=text("estado <> 'cancelada'"),
            using="gist",
            name="ex_citas_sin_empalmes",
        ),
    )

    medico_id: Mapped[uuid.UUID]
    sede_id: Mapped[uuid.UUID]
    paciente_id: Mapped[uuid.UUID]
    solicitud_id: Mapped[uuid.UUID | None]
    inicio: Mapped[datetime]
    fin: Mapped[datetime]
    tipo: Mapped[str]
    estado: Mapped[str] = mapped_column(server_default="por_confirmar")
    creada_en: Mapped[datetime] = ahora()


class Caso(DeConsultorio):
    """Caso quirúrgico (cirugía)."""

    __tablename__ = "casos"
    __table_args__ = tabla(
        fk("paciente_id", "pacientes"),
        fk("medico_id", "usuarios"),
        valores("origen", *CASO_ORIGENES),
        valores("estado", *CASO_ESTADOS),
    )

    paciente_id: Mapped[uuid.UUID]
    medico_id: Mapped[uuid.UUID]
    procedimiento: Mapped[str]
    hospital: Mapped[str | None]
    fecha: Mapped[datetime]
    equipo: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    origen: Mapped[str]
    estado: Mapped[str] = mapped_column(server_default="programado")
    creado_en: Mapped[datetime] = ahora()


class NotaInterna(DeConsultorio):
    __tablename__ = "notas_internas"
    __table_args__ = tabla(fk("autor_id", "usuarios"))

    autor_id: Mapped[uuid.UUID]
    texto: Mapped[str]
    menciones: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))
    recurso_tipo: Mapped[str | None]
    recurso_id: Mapped[uuid.UUID | None]
    creada_en: Mapped[datetime] = ahora()


class Pendiente(DeConsultorio):
    __tablename__ = "pendientes"
    __table_args__ = tabla(
        fk("asignado_a", "usuarios"),
        fk("paciente_id", "pacientes"),
        fk("caso_id", "casos"),
        valores("estado", *PENDIENTE_ESTADOS),
    )

    asignado_a: Mapped[uuid.UUID | None]
    paciente_id: Mapped[uuid.UUID | None]
    caso_id: Mapped[uuid.UUID | None]
    texto: Mapped[str]
    origen: Mapped[str]
    estado: Mapped[str] = mapped_column(server_default="abierto")
    creado_en: Mapped[datetime] = ahora()

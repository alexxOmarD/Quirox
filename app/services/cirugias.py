"""Registro de cirugías y urgencias (QRX-018, IDEA.md §4 paso 4)."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Caso, Paciente
from app.services import bitacora, pendientes
from app.services.auth import UsuarioSesion
from app.services.tiempo_real import publicar


class NoEncontrado(Exception):
    """El paciente o el médico no existen en este consultorio."""


class MedicoSinElegir(Exception):
    """Registra la asistente y hay más de un médico (o ninguno)."""


class MedicoAjeno(Exception):
    """Un médico intentó registrar a nombre de otro."""


class YaRegistrada(Exception):
    """Misma cirugía, mismo paciente y misma hora: casi siempre un doble toque."""


def _medico(db: Session, quien: UsuarioSesion, pedido: uuid.UUID | None) -> uuid.UUID:
    if quien.rol == "medico":
        if pedido not in (None, quien.id):
            raise MedicoAjeno
        return quien.id
    consulta = select(Usuario.id).where(
        Usuario.consultorio_id == quien.consultorio_id, Usuario.rol == "medico", Usuario.activo
    )
    if pedido is not None:
        if (medico := db.scalar(consulta.where(Usuario.id == pedido))) is None:
            raise NoEncontrado
        return medico
    medicos = db.scalars(consulta.limit(2)).all()
    if len(medicos) != 1:
        raise MedicoSinElegir
    return medicos[0]


def registrar(
    db: Session,
    quien: UsuarioSesion,
    datos: dict,
    *,
    aseguradora: str | None,
    medico_id: uuid.UUID | None,
) -> tuple[Caso, str]:
    """Guarda la cirugía, sus pendientes, los avisos y la bitácora. No confirma."""
    # La fila del paciente se aparta para que dos toques a la vez no registren dos cirugías.
    paciente = db.scalar(
        select(Paciente)
        .where(Paciente.id == datos["paciente_id"], Paciente.consultorio_id == quien.consultorio_id)
        .with_for_update()
    )
    if paciente is None:
        raise NoEncontrado
    medico = _medico(db, quien, medico_id)
    repetida = db.scalar(
        select(Caso.id)
        .where(
            Caso.consultorio_id == quien.consultorio_id,
            Caso.paciente_id == paciente.id,
            Caso.fecha == datos["fecha"],
            Caso.procedimiento == datos["procedimiento"],
            Caso.estado != "cancelado",
        )
        .limit(1)
    )
    if repetida:
        raise YaRegistrada
    caso = Caso(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, medico_id=medico, **datos
    )  # fmt: skip
    db.add(caso)
    db.flush()
    publicar(db, "cirugia.registrada", {"caso_id": str(caso.id), "paciente_id": str(paciente.id)})
    pendientes.crear_de_cirugia(db, caso, aseguradora)
    bitacora.registrar(db, quien, "cirugia.registrada", "caso", caso.id)
    return caso, paciente.nombre


def listar(
    db: Session,
    consultorio_id: uuid.UUID,
    desde: datetime,
    hasta: datetime,
    medico_id: uuid.UUID | None = None,
) -> list[tuple[Caso, str]]:
    """Las del rango [desde, hasta), para el calendario; las canceladas no aparecen."""
    consulta = (
        select(Caso, Paciente.nombre)
        .join(
            Paciente,
            (Paciente.id == Caso.paciente_id) & (Paciente.consultorio_id == Caso.consultorio_id),
        )
        .where(
            Caso.consultorio_id == consultorio_id,
            Caso.fecha >= desde,
            Caso.fecha < hasta,
            Caso.estado != "cancelado",
        )
        .order_by(Caso.fecha, Caso.id)
    )
    if medico_id is not None:
        consulta = consulta.where(Caso.medico_id == medico_id)
    return [tuple(f) for f in db.execute(consulta)]

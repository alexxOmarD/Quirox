"""Pendientes de la asistente (QRX-018, IDEA.md §4 paso 4)."""

import uuid

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Caso, Paciente, Pendiente
from app.services.tiempo_real import publicar

ORIGEN_CIRUGIA = "cirugia"
LIMITE = 200


class PendienteCancelado(Exception):
    """Ya no hace falta hacerlo: no se puede marcar como hecho."""


def textos_de_cirugia(aseguradora: str | None) -> list[str]:
    textos = [f"Pedir los documentos de {aseguradora}"] if aseguradora else []
    return [*textos, "Preparar el informe médico", "Registrar los honorarios"]


def _asistente_unica(db: Session, consultorio_id: uuid.UUID) -> uuid.UUID | None:
    """Con varias asistentes no se adivina: queda sin asignar y lo toma cualquiera."""
    ids = db.scalars(
        select(Usuario.id)
        .where(Usuario.consultorio_id == consultorio_id, Usuario.rol == "asistente", Usuario.activo)
        .limit(2)
    ).all()
    return ids[0] if len(ids) == 1 else None


def crear_de_cirugia(db: Session, caso: Caso, aseguradora: str | None) -> list[Pendiente]:
    """Los guarda y avisa de cada uno. No confirma: lo hace quien registra la cirugía."""
    asignado = _asistente_unica(db, caso.consultorio_id)
    nuevos = [
        Pendiente(
            id=uuid.uuid4(),
            consultorio_id=caso.consultorio_id,
            asignado_a=asignado,
            paciente_id=caso.paciente_id,
            caso_id=caso.id,
            texto=texto,
            origen=ORIGEN_CIRUGIA,
        )
        for texto in textos_de_cirugia(aseguradora)
    ]
    db.add_all(nuevos)
    db.flush()
    for pendiente in nuevos:
        publicar(db, "pendiente.creado", {"pendiente_id": str(pendiente.id)})
    return nuevos


def abiertos(db: Session, consultorio_id: uuid.UUID) -> list[tuple[Pendiente, str, str]]:
    """Lo más antiguo primero, con el nombre del paciente y el procedimiento."""
    filas = db.execute(
        select(Pendiente, Paciente.nombre, Caso.procedimiento)
        .outerjoin(
            Paciente,
            (Paciente.id == Pendiente.paciente_id)
            & (Paciente.consultorio_id == Pendiente.consultorio_id),
        )
        .outerjoin(
            Caso,
            (Caso.id == Pendiente.caso_id) & (Caso.consultorio_id == Pendiente.consultorio_id),
        )
        .where(Pendiente.consultorio_id == consultorio_id, Pendiente.estado == "abierto")
        .order_by(
            Pendiente.creado_en,
            Pendiente.caso_id,
            # Los de una cirugía nacen en el mismo instante: primero lo que depende de otros.
            case((Pendiente.texto.startswith("Pedir "), 0), else_=1),
            Pendiente.texto,
            Pendiente.id,
        )
        .limit(LIMITE)
    )
    return [tuple(f) for f in filas]


def marcar_hecho(pendiente: Pendiente) -> Pendiente:
    if pendiente.estado == "cancelado":
        raise PendienteCancelado
    pendiente.estado = "hecho"
    return pendiente

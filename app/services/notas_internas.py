"""Notas internas entre doctor y asistente y sus @menciones (QRX-031, IDEA.md §6 NotaInterna).

Cada mención crea un pendiente para esa persona (`origen = "mencion"`) y publica `pendiente.creado`
en la misma transacción. Las menciones se resuelven aquí, contra usuarios del consultorio: el texto
libre del cliente nunca decide a quién se avisa. El texto de la nota es dato de salud: no se copia a
los pendientes, los eventos ni la bitácora (solo ids).

No confirma la transacción: lo hace el router.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Cita, NotaInterna, Paciente, Pendiente
from app.models.cobros import Tramite
from app.schemas.agenda import NotaInternaCrear
from app.services.tiempo_real import publicar

# Recurso al que puede ligarse una nota: tabla del modelo y de dónde sale el paciente.
RECURSOS = {"paciente": Paciente, "cita": Cita, "tramite": Tramite}
ORIGEN_MENCION = "mencion"
TEXTO_PENDIENTE = "Te mencionaron en una nota interna"
MAX_MENCIONES = 10
LIMITE = 200
ROLES_MENCIONABLES = ("medico", "asistente")


class RecursoInexistente(Exception):
    """Lo ligado (o a quien se menciona) no existe en este consultorio. Igual para lo ajeno."""


def _paciente_de(db: Session, consultorio_id: uuid.UUID, tipo: str, id_: uuid.UUID) -> uuid.UUID:
    if tipo not in RECURSOS:
        raise ValueError("recurso_tipo no válido")
    if tipo == "paciente":
        modelo_id = db.scalar(
            select(Paciente.id).where(Paciente.id == id_, Paciente.consultorio_id == consultorio_id)
        )
        if modelo_id is None:
            raise RecursoInexistente
        return modelo_id
    modelo = RECURSOS[tipo]
    paciente = db.scalar(
        select(modelo.paciente_id).where(modelo.id == id_, modelo.consultorio_id == consultorio_id)
    )
    if paciente is None:
        raise RecursoInexistente
    return paciente


def _mencionables(db: Session, consultorio_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
    validos = set(
        db.scalars(
            select(Usuario.id).where(
                Usuario.consultorio_id == consultorio_id,
                Usuario.id.in_(ids),
                Usuario.activo,
                Usuario.rol.in_(ROLES_MENCIONABLES),
            )
        ).all()
    )
    if validos != set(ids):
        raise RecursoInexistente


def crear(
    db: Session, consultorio_id: uuid.UUID, autor_id: uuid.UUID, datos: NotaInternaCrear
) -> NotaInterna:
    if (datos.recurso_tipo is None) != (datos.recurso_id is None):
        raise ValueError("recurso_tipo y recurso_id van juntos")
    menciones = list(dict.fromkeys(datos.menciones))
    if len(menciones) > MAX_MENCIONES:
        raise ValueError("demasiadas menciones")

    paciente = None
    if datos.recurso_tipo is not None and datos.recurso_id is not None:
        paciente = _paciente_de(db, consultorio_id, datos.recurso_tipo, datos.recurso_id)
    if menciones:
        _mencionables(db, consultorio_id, menciones)

    nota = NotaInterna(
        id=uuid.uuid4(),
        consultorio_id=consultorio_id,
        autor_id=autor_id,
        texto=datos.texto,
        menciones=menciones,
        recurso_tipo=datos.recurso_tipo,
        recurso_id=datos.recurso_id,
    )
    db.add(nota)
    db.flush()

    nuevos = [
        Pendiente(
            id=uuid.uuid4(),
            consultorio_id=consultorio_id,
            asignado_a=mencionado,
            paciente_id=paciente,
            texto=TEXTO_PENDIENTE,
            origen=ORIGEN_MENCION,
        )
        for mencionado in menciones
    ]
    db.add_all(nuevos)
    db.flush()
    for pendiente in nuevos:
        publicar(db, "pendiente.creado", {"pendiente_id": str(pendiente.id)})
    return nota


def listar(
    db: Session,
    consultorio_id: uuid.UUID,
    recurso_tipo: str | None,
    recurso_id: uuid.UUID | None,
) -> list[NotaInterna]:
    """El hilo de un registro, de la más antigua a la más nueva."""
    consulta = select(NotaInterna).where(NotaInterna.consultorio_id == consultorio_id)
    if recurso_tipo is not None and recurso_id is not None:
        if recurso_tipo not in RECURSOS:
            raise ValueError("recurso_tipo no válido")
        _paciente_de(db, consultorio_id, recurso_tipo, recurso_id)
        consulta = consulta.where(
            NotaInterna.recurso_tipo == recurso_tipo, NotaInterna.recurso_id == recurso_id
        )
    return list(
        db.scalars(consulta.order_by(NotaInterna.creada_en, NotaInterna.id).limit(LIMITE)).all()
    )

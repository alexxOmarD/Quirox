"""Agenda (IDEA.md §4 paso 2 y §5): convertir una solicitud en cita, confirmar, reprogramar, cancelar.

El empalme lo decide la base (`ex_citas_sin_empalmes`, [inicio, fin) por médico, sin contar las
canceladas): aquí solo se traduce su error a un 409. Así dos asistentes a la vez no pueden pasar.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Cita, Paciente, Sede, Solicitud
from app.models.expediente import Consentimiento
from app.services import pacientes, tiempo_real

EMPALME = "23P01"  # exclusion_violation
ACTIVAS = ("por_confirmar", "confirmada")


@dataclass
class Resultado:
    cita: Cita | None = None
    error: int | None = None
    detalle: str = ""
    duplicados: list[Paciente] = field(default_factory=list)


OCUPADO = Resultado(error=409, detalle="ese horario ya está ocupado para ese médico")


def _guardar(db: Session) -> bool:
    """Intenta escribir; False si el horario choca con otra cita (la base lo rechaza)."""
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as falla:
        if getattr(falla.orig, "sqlstate", None) == EMPALME:
            return False
        raise
    return True


def _ligar_consentimiento(
    db: Session, consultorio_id: uuid.UUID, solicitud: Solicitud, paciente: Paciente
) -> None:
    """P2c: el consentimiento del formulario pasa al paciente solo si aún no tiene registros."""
    tiene = db.scalar(
        select(Consentimiento.id)
        .where(
            Consentimiento.consultorio_id == consultorio_id,
            Consentimiento.paciente_id == paciente.id,
        )
        .limit(1)
    )
    if tiene is None:
        db.execute(
            update(Consentimiento)
            .where(
                Consentimiento.consultorio_id == consultorio_id,
                Consentimiento.solicitud_id == solicitud.id,
                Consentimiento.paciente_id.is_(None),
            )
            .values(paciente_id=paciente.id)
        )


def crear(
    db: Session,
    quien,
    *,
    medico_id: uuid.UUID,
    sede_id: uuid.UUID,
    inicio: datetime,
    fin: datetime,
    tipo: str,
    paciente_id: uuid.UUID | None,
    solicitud_id: uuid.UUID | None,
    confirmar_duplicado: bool,
) -> Resultado:
    """`quien` es la `UsuarioSesion` que la captura: queda en la bitácora (QRX-026)."""
    from app.services import bitacora

    consultorio_id = quien.consultorio_id
    medico = db.scalar(
        select(Usuario).where(
            Usuario.id == medico_id,
            Usuario.consultorio_id == consultorio_id,
            Usuario.rol == "medico",
            Usuario.activo,
        )
    )
    sede = db.scalar(
        select(Sede.id).where(Sede.id == sede_id, Sede.consultorio_id == consultorio_id)
    )
    if medico is None or sede is None:
        return Resultado(error=404, detalle="médico o sede no encontrados")

    solicitud = None
    if solicitud_id is not None:
        solicitud = db.scalar(
            select(Solicitud)
            .where(Solicitud.id == solicitud_id, Solicitud.consultorio_id == consultorio_id)
            .with_for_update()
        )
        if solicitud is None:
            return Resultado(error=404, detalle="solicitud no encontrada")
        if solicitud.estado != "nueva":
            return Resultado(error=409, detalle="la solicitud ya no está nueva")

    ligar = False
    if paciente_id is not None:
        paciente = db.scalar(
            select(Paciente).where(
                Paciente.id == paciente_id, Paciente.consultorio_id == consultorio_id
            )
        )
        if paciente is None:
            return Resultado(error=404, detalle="paciente no encontrado")
    elif solicitud is not None:
        existentes = pacientes.duplicados(db, consultorio_id, solicitud.telefono)
        if existentes and not confirmar_duplicado:
            return Resultado(error=409, detalle="duplicado", duplicados=existentes)
        paciente = pacientes.crear(
            db, consultorio_id, {"nombre": solicitud.nombre, "telefono": solicitud.telefono}
        )
        # P2c: el formulario es público y no identifica a quien lo llena. Su consentimiento solo
        # pasa a una ficha recién creada y sin duplicado; en cualquier otro caso se queda en la solicitud.
        ligar = not existentes
    else:
        return Resultado(error=422, detalle="falta el paciente o la solicitud")

    cita = Cita(
        id=uuid.uuid4(), consultorio_id=consultorio_id, medico_id=medico_id, sede_id=sede_id,
        paciente_id=paciente.id, solicitud_id=solicitud_id, inicio=inicio, fin=fin, tipo=tipo,
    )  # fmt: skip
    db.add(cita)
    if not _guardar(db):
        db.rollback()
        return OCUPADO
    datos = {"cita_id": str(cita.id)}
    if solicitud is not None:
        solicitud.estado = "convertida"
        solicitud.paciente_id = paciente.id
        db.flush()
        if ligar:
            _ligar_consentimiento(db, consultorio_id, solicitud, paciente)
        datos["solicitud_id"] = str(solicitud.id)
    tiempo_real.publicar(db, "cita.creada", datos)
    bitacora.registrar(db, quien, "cita.creada", "cita", cita.id)
    db.commit()
    return Resultado(cita=cita)


def _propia(db: Session, consultorio_id: uuid.UUID, cita_id: uuid.UUID) -> Cita | None:
    return db.scalar(
        select(Cita)
        .where(Cita.id == cita_id, Cita.consultorio_id == consultorio_id)
        .with_for_update()
    )


def cambiar_estado(
    db: Session, consultorio_id: uuid.UUID, cita_id: uuid.UUID, nuevo: str
) -> Resultado:
    cita = _propia(db, consultorio_id, cita_id)
    if cita is None:
        return Resultado(error=404, detalle="no encontrado")
    permitido = ("por_confirmar",) if nuevo == "confirmada" else ACTIVAS
    if cita.estado not in permitido:
        db.rollback()
        return Resultado(
            error=409, detalle=f"una cita {cita.estado.replace('_', ' ')} no pasa a {nuevo}"
        )
    cita.estado = nuevo
    tiempo_real.publicar(db, "cita.actualizada", {"cita_id": str(cita.id)})
    db.commit()
    return Resultado(cita=cita)


def reprogramar(
    db: Session, consultorio_id: uuid.UUID, cita_id: uuid.UUID, inicio: datetime, fin: datetime
) -> Resultado:
    cita = _propia(db, consultorio_id, cita_id)
    if cita is None:
        return Resultado(error=404, detalle="no encontrado")
    if cita.estado not in ACTIVAS:
        db.rollback()
        return Resultado(error=409, detalle="una cita cancelada o atendida no se reprograma")
    cita.inicio, cita.fin = inicio, fin
    if not _guardar(db):
        db.rollback()
        return OCUPADO
    tiempo_real.publicar(db, "cita.actualizada", {"cita_id": str(cita.id)})
    db.commit()
    return Resultado(cita=cita)


def listar(
    db: Session,
    consultorio_id: uuid.UUID,
    desde: datetime,
    hasta: datetime,
    medico_id=None,
    sede_id=None,
):
    consulta = (
        select(Cita, Paciente.nombre)
        .join(
            Paciente,
            (Paciente.id == Cita.paciente_id) & (Paciente.consultorio_id == Cita.consultorio_id),
        )
        .where(Cita.consultorio_id == consultorio_id, Cita.inicio < hasta, Cita.fin > desde)
        .order_by(Cita.inicio, Cita.id)
        .limit(500)
    )
    if medico_id is not None:
        consulta = consulta.where(Cita.medico_id == medico_id)
    if sede_id is not None:
        consulta = consulta.where(Cita.sede_id == sede_id)
    return db.execute(consulta).all()


def opciones(db: Session, consultorio_id: uuid.UUID):
    medicos = db.execute(
        select(Usuario.id, Usuario.nombre)
        .where(Usuario.consultorio_id == consultorio_id, Usuario.rol == "medico", Usuario.activo)
        .order_by(Usuario.nombre, Usuario.id)
    ).all()
    sedes = db.execute(
        select(Sede.id, Sede.nombre)
        .where(Sede.consultorio_id == consultorio_id)
        .order_by(Sede.nombre, Sede.id)
    ).all()
    return medicos, sedes

"""Administrar usuarios del consultorio: desactivar y cambiar rol (spec 001 I6, R6, S4)."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.acceso import Invitacion, Usuario
from app.services import auth

NO_ENCONTRADO = 404
PROHIBIDO = 403
CONFLICTO = 409


def listar(db: Session, consultorio_id: uuid.UUID) -> list[Usuario]:
    return list(
        db.scalars(
            select(Usuario).where(Usuario.consultorio_id == consultorio_id).order_by(Usuario.nombre)
        )
    )


def _tomar_medicos_y(
    db: Session, quien: auth.UsuarioSesion, objetivo_id: uuid.UUID
) -> tuple[Usuario | None, Usuario | None, int]:
    """Aparta a todos los médicos y al objetivo, siempre en el mismo orden.

    Así dos médicos que se desactivan entre sí a la vez se turnan y el segundo ve el resultado
    del primero: no se puede dejar al consultorio sin médico (R6) ni haber interbloqueos.

    `key_share`: quien liga algo a un médico (sus avisos en un aparato) no espera a este candado.
    Podría tener ya tomada una fila que la baja va a borrar, y las dos se trabarían.
    """
    filas = db.scalars(
        select(Usuario)
        .where(
            Usuario.consultorio_id == quien.consultorio_id,
            (Usuario.rol == "medico") | (Usuario.id == objetivo_id),
        )
        .order_by(Usuario.id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).all()
    actor = next((u for u in filas if u.id == quien.id), None)
    objetivo = next((u for u in filas if u.id == objetivo_id), None)
    activos = sum(1 for u in filas if u.rol == "medico" and u.activo)
    return actor, objetivo, activos


def _revisar(
    quien: auth.UsuarioSesion, actor: Usuario | None, objetivo: Usuario | None
) -> int | None:
    if actor is None or not actor.activo or actor.rol != "medico":
        return PROHIBIDO  # la sesión era válida al llegar, pero ya no administra
    if objetivo is None:
        return NO_ENCONTRADO
    if objetivo.id == quien.id:
        return CONFLICTO  # R6: nadie se desactiva ni se quita el rol a sí mismo
    return None


def _revocar_invitaciones(db: Session, consultorio_id: uuid.UUID, creada_por: uuid.UUID) -> None:
    """Lo que alguien invitó deja de servir cuando pierde esa facultad (I6)."""
    db.execute(
        update(Invitacion)
        .where(
            Invitacion.consultorio_id == consultorio_id,
            Invitacion.creada_por == creada_por,
            Invitacion.usada_en.is_(None),
            Invitacion.revocada_en.is_(None),
        )
        .values(revocada_en=func.now())
    )


def desactivar(db: Session, quien: auth.UsuarioSesion, objetivo_id: uuid.UUID) -> int | None:
    """Devuelve el código de error HTTP, o None si salió bien."""
    actor, objetivo, activos = _tomar_medicos_y(db, quien, objetivo_id)
    if error := _revisar(quien, actor, objetivo):
        db.rollback()
        return error
    assert objetivo is not None
    if objetivo.rol == "medico" and objetivo.activo and activos <= 1:
        db.rollback()
        return CONFLICTO
    objetivo.activo = False
    db.flush()
    # S4 e I6: primero cambia `usuarios`, después caen sus sesiones y las invitaciones que creó.
    auth.revocar_sesiones(
        db, auth.UsuarioSesion(objetivo.id, objetivo.nombre, objetivo.rol, objetivo.consultorio_id)
    )
    _revocar_invitaciones(db, quien.consultorio_id, objetivo.id)
    db.commit()
    auth.evento("usuario_desactivado", usuario_id=objetivo_id, consultorio_id=quien.consultorio_id)
    return None


def cambiar_rol(
    db: Session, quien: auth.UsuarioSesion, objetivo_id: uuid.UUID, rol: str
) -> int | None:
    actor, objetivo, activos = _tomar_medicos_y(db, quien, objetivo_id)
    if error := _revisar(quien, actor, objetivo):
        db.rollback()
        return error
    assert objetivo is not None
    if objetivo.rol == "medico" and rol != "medico" and objetivo.activo and activos <= 1:
        db.rollback()
        return CONFLICTO
    if objetivo.rol == "medico" and rol != "medico":
        # Un médico degradado no puede usar sus ligas pendientes para volver a serlo. La
        # revocación espera el candado de cada invitación, así que también gana la carrera.
        _revocar_invitaciones(db, quien.consultorio_id, objetivo.id)
    objetivo.rol = rol
    db.commit()
    auth.evento("rol_cambiado", usuario_id=objetivo_id, consultorio_id=quien.consultorio_id)
    return None

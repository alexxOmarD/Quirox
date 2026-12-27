"""Invitar y aceptar invitaciones (spec 001 I1–I8, QRX-032).

La liga la lleva el médico a mano (no hay proveedor de correo, `IDEA.md` §7). El token solo se
muestra una vez; en la base queda su hash. Aceptar no pasa por RLS al principio: la función
`auth_invitacion` (SECURITY DEFINER) devuelve el consultorio, y desde ahí todo corre fijado.
"""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import fijar_consultorio
from app.models.acceso import Invitacion, Usuario
from app.services import auth

VIDA = timedelta(hours=72)  # spec 001: {vida invitación}
INVALIDA = 410  # vencida, usada, revocada, inexistente o de un correo ya registrado: igual (I4, I8)

_CONSUMIR = text(
    """
    UPDATE invitaciones SET usada_en = now()
    WHERE id = :id AND consultorio_id = :consultorio
      AND usada_en IS NULL AND revocada_en IS NULL AND expira_en > now()
      AND EXISTS (
        SELECT 1 FROM usuarios u
        WHERE u.id = invitaciones.creada_por AND u.consultorio_id = invitaciones.consultorio_id
          AND u.activo AND u.rol = 'medico'
      )
    RETURNING id
    """
)


def invitar(db: Session, quien: auth.UsuarioSesion, correo: str, rol: str) -> str:
    """Crea la invitación y devuelve el token. No averigua si el correo ya existe (I8)."""
    token = secrets.token_urlsafe(32)
    db.add(
        Invitacion(
            consultorio_id=quien.consultorio_id,
            creada_por=quien.id,
            correo=auth.normalizar_correo(correo),
            rol=rol,
            token_hash=auth.hash_token(token),
            expira_en=func.now() + VIDA,
        )
    )
    db.commit()
    auth.evento("invitacion_creada", usuario_id=quien.id, consultorio_id=quien.consultorio_id)
    return token


def _quemar(db: Session, consultorio_id: uuid.UUID, invitacion_id: uuid.UUID) -> None:
    """Una liga de un correo ya registrado no se puede repetir: cada intento costaría un hash."""
    fijar_consultorio(db, consultorio_id)
    db.execute(
        text(
            "UPDATE invitaciones SET revocada_en = now() "
            "WHERE id = :id AND consultorio_id = :c AND usada_en IS NULL AND revocada_en IS NULL"
        ),
        {"id": invitacion_id, "c": consultorio_id},
    )
    db.commit()


def aceptar(db: Session, token: str, nombre: str, contrasena: str, ip: str) -> auth.Resultado:
    if not auth.contrasena_valida(contrasena):
        return auth.Resultado(error=422)
    if falta := auth.frenar_ip(db, ip):
        return auth.Resultado(error=429, reintentar_en=falta)

    fila = db.execute(
        text("SELECT * FROM auth_invitacion(:t)"), {"t": auth.hash_token(token)}
    ).first()
    if fila is None:
        return auth.Resultado(error=INVALIDA)
    fijar_consultorio(db, fila.consultorio_id)
    contrasena_hash = auth.hash_contrasena(contrasena)  # lo caro, antes de tomar nada

    # I7: se consume y se crea el usuario en la misma transacción; dos aceptaciones a la vez no
    # pueden pasar las dos porque la segunda espera la fila y ya la encuentra usada.
    consumida = db.execute(_CONSUMIR, {"id": fila.id, "consultorio": fila.consultorio_id}).first()
    if consumida is None:
        db.rollback()
        return auth.Resultado(error=INVALIDA)
    try:
        usuario_id = uuid.uuid4()
        db.add(
            Usuario(
                id=usuario_id,
                consultorio_id=fila.consultorio_id,
                correo=fila.correo,
                nombre=nombre,
                contrasena_hash=contrasena_hash,
                rol=fila.rol,
            )
        )
        db.flush()
    except IntegrityError:
        # I5: el correo ya es de alguien (de este consultorio o de otro). Ni se crea otra cuenta
        # ni se mueve a nadie, y se responde como una liga inválida (I8).
        db.rollback()
        _quemar(db, fila.consultorio_id, fila.id)
        return auth.Resultado(error=INVALIDA)
    db.commit()
    auth.evento("invitacion_aceptada", usuario_id=usuario_id, consultorio_id=fila.consultorio_id)
    return auth.Resultado()

"""Pacientes: alta, edición, búsqueda y aviso de posible duplicado (QRX-012)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.agenda import Paciente

# Menos dígitos que esto no identifican a nadie: no se comparan ni se buscan como teléfono.
MIN_DIGITOS = 7
# Lo que se compara de un teléfono: los últimos 10 dígitos, para que +52 y 55 sean el mismo.
DIGITOS_CLAVE = 10


def solo_digitos(texto: str | None) -> str:
    return "".join(c for c in texto or "" if c.isdigit())


def clave_telefono(telefono: str | None) -> str | None:
    digitos = solo_digitos(telefono)
    return digitos[-DIGITOS_CLAVE:] if len(digitos) >= MIN_DIGITOS else None


def _digitos_sql():
    return func.regexp_replace(Paciente.telefono, r"\D", "", "g")


def duplicados(
    db: Session, consultorio_id: uuid.UUID, telefono: str | None, excepto: uuid.UUID | None = None
) -> list[Paciente]:
    """Fichas del consultorio con el mismo teléfono; la que se está editando no cuenta."""
    clave = clave_telefono(telefono)
    if clave is None:
        return []
    consulta = select(Paciente).where(
        Paciente.consultorio_id == consultorio_id,
        Paciente.telefono.is_not(None),
        func.right(_digitos_sql(), DIGITOS_CLAVE) == clave,
    )
    if excepto is not None:
        consulta = consulta.where(Paciente.id != excepto)
    return list(db.scalars(consulta.order_by(Paciente.nombre, Paciente.id)))


@dataclass(frozen=True)
class Pagina:
    items: list[Paciente]
    total: int


def _escapar(texto: str) -> str:
    """`%` y `_` se buscan tal cual: ya no son comodines de LIKE."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def buscar(
    db: Session, consultorio_id: uuid.UUID, q: str | None, limite: int, desplazar: int
) -> Pagina:
    """Por teléfono si lo escrito parece uno (dígitos y signos, sin letras); si no, por nombre."""
    filtros = [Paciente.consultorio_id == consultorio_id]
    q = (q or "").strip()
    digitos = solo_digitos(q)
    if q and not any(c.isalpha() for c in q) and len(digitos) >= 3:
        filtros.append(_digitos_sql().like(f"%{digitos}%"))
    elif q:
        filtros.append(Paciente.nombre.ilike(f"%{_escapar(q)}%", escape="\\"))
    total = db.scalar(select(func.count()).select_from(Paciente).where(*filtros))
    items = db.scalars(
        select(Paciente)
        .where(*filtros)
        .order_by(Paciente.nombre, Paciente.id)
        .limit(limite)
        .offset(desplazar)
    )
    return Pagina(list(items), total or 0)


def crear(db: Session, consultorio_id: uuid.UUID, datos: dict) -> Paciente:
    paciente = Paciente(consultorio_id=consultorio_id, **datos)
    db.add(paciente)
    db.flush()
    return paciente


def editar(paciente: Paciente, cambios: dict) -> Paciente:
    for campo, valor in cambios.items():
        setattr(paciente, campo, valor)
    return paciente

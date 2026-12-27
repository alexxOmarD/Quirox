"""Solicitudes de cita desde el formulario público (IDEA.md §4 paso 1; spec 002 P1 y P2).

El formulario no tiene sesión: el consultorio sale del `slug` que trae, y desde ahí todo ocurre
bajo RLS. El consentimiento se guarda en la misma transacción que la solicitud: sin él no hay fila.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import fijar_consultorio
from app.models.acceso import IntentoLogin
from app.models.agenda import Solicitud
from app.models.expediente import AvisoPrivacidad, Consentimiento
from app.services import auth, tiempo_real

# Cada IP, 5 envíos cada 15 minutos. Cuenta aparte de la del login: un consultorio comparte su wifi.
ENVIOS_TECHO = 5
ENVIOS_VENTANA = timedelta(minutes=15)
_MARCA = auth.hash_token("formulario-solicitudes")
# Tope por consultorio y hora: varias IPs juntas no pueden llenar la bandeja de la asistente.
TOPE_POR_CONSULTORIO = 60
ESPERA_TOPE = 600
# `tipo` no lo define IDEA.md: el formulario público solo pide cita. No verificado con el cliente.
TIPO = "cita"


@dataclass
class Resultado:
    error: int | None = None
    reintentar_en: int = 0
    folio: str = ""
    solicitud_id: uuid.UUID | None = None
    liga_whatsapp: str = ""


def _frenar(db: Session, ip: str) -> int:
    """Anota el envío de la IP; si ya pasó el techo devuelve los segundos que faltan."""
    auth._turno(db, f"solicitud-ip:{ip}")
    previos = db.scalars(
        select(IntentoLogin.creado_en)
        .where(
            IntentoLogin.ip == ip,
            IntentoLogin.correo_hash == _MARCA,
            IntentoLogin.creado_en > func.now() - ENVIOS_VENTANA,
        )
        .order_by(IntentoLogin.creado_en.desc())
        .limit(ENVIOS_TECHO)
    ).all()
    lleno = len(previos) >= ENVIOS_TECHO
    if not lleno:
        db.add(IntentoLogin(correo_hash=_MARCA, ip=ip))
    db.commit()
    return auth._segundos_hasta(previos[-1] + ENVIOS_VENTANA) if lleno else 0


def _turno_del_consultorio(db: Session, consultorio_id: uuid.UUID) -> None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"folio-solicitud:{consultorio_id}"},
    )


def _siguiente_folio(db: Session, consultorio_id: uuid.UUID) -> str:
    """`SOL-000123`, consecutivo por consultorio. El candado dura hasta el commit: dos envíos a la
    vez no leen el mismo máximo."""
    _turno_del_consultorio(db, consultorio_id)
    ultimo = db.scalar(
        text(
            "SELECT coalesce(max(substring(folio from 5)::int), 0) FROM solicitudes "
            "WHERE consultorio_id = :c"
        ),
        {"c": consultorio_id},
    )
    return f"SOL-{ultimo + 1:06d}"


def _una_linea(valor: str) -> str:
    """Un salto de línea en un campo no debe poder agregar renglones falsos al mensaje."""
    return " ".join(valor.split())


def mensaje_whatsapp(
    folio: str, nombre: str, telefono: str, motivo: str, aseguradora: str | None
) -> str:
    nombre, telefono, motivo = _una_linea(nombre), _una_linea(telefono), _una_linea(motivo)
    aseguradora = _una_linea(aseguradora) if aseguradora else None
    lineas = [
        "Hola, quiero agendar una cita.",
        f"Folio: {folio}",
        f"Nombre: {nombre}",
        f"Teléfono: {telefono}",
        f"Motivo: {motivo}",
    ]
    if aseguradora:
        lineas.append(f"Seguro: {aseguradora}")
    return "\n".join(lineas)


def crear(
    db: Session,
    ip: str,
    consultorio: str,
    nombre: str,
    telefono: str,
    motivo: str,
    aseguradora: str | None,
    ia_terceros: bool,
) -> Resultado:
    if falta := _frenar(db, ip):
        return Resultado(error=429, reintentar_en=falta)

    consultorio_id = db.scalar(text("SELECT auth_consultorio_por_slug(:s)"), {"s": consultorio})
    if consultorio_id is None:
        return Resultado(error=404)
    fijar_consultorio(db, consultorio_id)

    # P1: el texto vigente es la versión más alta. Sin aviso no se recaban datos.
    aviso = db.scalar(select(AvisoPrivacidad.id).order_by(AvisoPrivacidad.version.desc()).limit(1))
    if aviso is None:
        db.rollback()
        return Resultado(error=503)

    _turno_del_consultorio(db, consultorio_id)
    recientes = db.scalar(
        select(func.count())
        .select_from(Solicitud)
        .where(Solicitud.creada_en > func.now() - timedelta(hours=1))
    )
    if recientes >= TOPE_POR_CONSULTORIO:
        db.rollback()
        return Resultado(error=429, reintentar_en=ESPERA_TOPE)

    folio = _siguiente_folio(db, consultorio_id)
    solicitud = Solicitud(
        id=uuid.uuid4(),
        consultorio_id=consultorio_id,
        folio=folio,
        nombre=nombre,
        telefono=telefono,
        motivo=motivo,
        tipo=TIPO,
        aseguradora=aseguradora,
    )
    db.add(solicitud)
    db.flush()
    db.add(
        Consentimiento(
            consultorio_id=consultorio_id,
            tipo="otorgamiento",
            solicitud_id=solicitud.id,
            aviso_id=aviso,
            decisiones={
                "atencion": "aceptada",
                "ia_terceros": "aceptada" if ia_terceros else "negada",
            },
            medio="formulario",
        )
    )
    # Solo ids y folio: NOTIFY no pasa por RLS, y la bandeja relee la solicitud con su sesión.
    tiempo_real.publicar(
        db, "solicitud.creada", {"solicitud_id": str(solicitud.id), "folio": folio}
    )
    db.commit()
    return Resultado(
        folio=folio,
        solicitud_id=solicitud.id,
        liga_whatsapp="https://wa.me/?text="
        + quote(mensaje_whatsapp(folio, nombre, telefono, motivo, aseguradora), safe=""),
    )

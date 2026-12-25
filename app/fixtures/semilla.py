"""Caso de referencia (IDEA.md §3): colecistectomía con pago directo de AXA.

Todo es ficticio y solo para desarrollo y pruebas. Idempotente. Sin `SEMILLA_CONTRASENA`
los usuarios semilla no pueden iniciar sesión.
"""

import os
import uuid
from datetime import UTC, date, datetime, timedelta

from argon2 import PasswordHasher
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.models.acceso import Consultorio, Usuario
from app.models.agenda import Caso, Cita, Paciente, Pendiente, Poliza, Sede, Solicitud
from app.models.cobros import Cargo, LineaCargo, Tramite, TramiteHistorial
from app.models.expediente import AvisoPrivacidad
from app.models.sistema import Contador

_ESPACIO = uuid.UUID("9b1f0c4e-5d0a-4a53-9a53-2f6d7a1c0007")


def _id(nombre: str) -> uuid.UUID:
    return uuid.uuid5(_ESPACIO, nombre)


def cargar(engine: Engine) -> dict[str, uuid.UUID]:
    nombres = (
        "consultorio", "medico", "asistente", "sede", "solicitud", "paciente", "cita",
        "caso", "cargo", "tramite",
    )  # fmt: skip
    ids = {n: _id(n) for n in nombres}
    contrasena = os.environ.get("SEMILLA_CONTRASENA")
    hash_ = PasswordHasher().hash(contrasena) if contrasena else "!"
    inicio = datetime(2027, 1, 11, 16, tzinfo=UTC)

    with Session(engine) as db, db.begin():
        # RLS está forzado: también el dueño de las tablas necesita el consultorio fijado.
        db.execute(
            text("SELECT set_config('app.consultorio_id', :c, true)"),
            {"c": str(ids["consultorio"])},
        )
        if db.scalar(select(Consultorio.id).where(Consultorio.id == ids["consultorio"])):
            return ids

        c = ids["consultorio"]
        # Cada grupo se escribe antes que el siguiente: no hay `relationship` que los ordene.
        grupos = [
            [Consultorio(id=c, nombre="Consultorio ficticio", slug="consultorio-demo")],
            [
                Usuario(
                    id=ids["medico"], consultorio_id=c, correo="medico@ejemplo.test",
                    nombre="Dr. Ficticio", rol="medico", contrasena_hash=hash_,
                    cedula="0000000",
                ),
                Usuario(
                    id=ids["asistente"], consultorio_id=c, correo="asistente@ejemplo.test",
                    nombre="Asistente Ficticia", rol="asistente", contrasena_hash=hash_,
                ),
                Sede(id=ids["sede"], consultorio_id=c, nombre="Consultorio centro"),
                Paciente(
                    id=ids["paciente"], consultorio_id=c, nombre="Paciente Ficticia",
                    nacimiento=date(1985, 4, 12), telefono="0000000000",
                ),
                AvisoPrivacidad(
                    id=_id("aviso"), consultorio_id=c, version=1,
                    texto="Aviso ficticio de desarrollo; no tiene validez legal.",
                    finalidades=[
                        {"clave": "atencion", "texto": "Atención médica", "obligatoria": True},
                        {"clave": "ia_terceros", "texto": "IA de terceros", "obligatoria": False},
                    ],
                ),
                Contador(consultorio_id=c, nombre="solicitud", valor=123),
            ],
            [
                Poliza(
                    id=_id("poliza"), consultorio_id=c, paciente_id=ids["paciente"],
                    aseguradora="AXA", numero="FICTICIA-0001",
                ),
                Solicitud(
                    id=ids["solicitud"], consultorio_id=c, folio="SOL-000123",
                    nombre="Paciente Ficticia", telefono="0000000000",
                    motivo="Dolor en hipocondrio derecho", tipo="consulta", aseguradora="AXA",
                    estado="convertida", paciente_id=ids["paciente"],
                ),
                Caso(
                    id=ids["caso"], consultorio_id=c, paciente_id=ids["paciente"],
                    medico_id=ids["medico"], procedimiento="Colecistectomía laparoscópica",
                    hospital="Hospital ficticio", fecha=inicio + timedelta(days=7),
                    origen="programada",
                ),
                Cargo(
                    id=ids["cargo"], consultorio_id=c, paciente_id=ids["paciente"],
                    origen_tipo="cirugia", origen_id=ids["caso"], creado_por=ids["asistente"],
                ),
            ],
            [
                Cita(
                    id=ids["cita"], consultorio_id=c, medico_id=ids["medico"],
                    sede_id=ids["sede"], paciente_id=ids["paciente"],
                    solicitud_id=ids["solicitud"], inicio=inicio,
                    fin=inicio + timedelta(minutes=30), tipo="consulta",
                ),
                LineaCargo(
                    id=_id("linea"), consultorio_id=c, cargo_id=ids["cargo"], posicion=1,
                    concepto="Honorarios quirúrgicos", cantidad=1, precio_centavos=4_500_000,
                    responsable="aseguradora", creada_por=ids["asistente"],
                ),
                Pendiente(
                    id=_id("pendiente"), consultorio_id=c, asignado_a=ids["asistente"],
                    paciente_id=ids["paciente"], caso_id=ids["caso"],
                    texto="Pedir documentos de la aseguradora", origen="cirugia",
                ),
                Tramite(
                    id=ids["tramite"], consultorio_id=c, paciente_id=ids["paciente"],
                    caso_id=ids["caso"], aseguradora="AXA", modalidad="pago_directo",
                    cargo_id=ids["cargo"],
                ),
            ],
            [
                TramiteHistorial(
                    id=_id("historial"), consultorio_id=c, tramite_id=ids["tramite"],
                    a="borrador", por=ids["asistente"],
                )
            ],
        ]  # fmt: skip
        for grupo in grupos:
            db.add_all(grupo)
            db.flush()
    return ids

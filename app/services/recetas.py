"""Recetas (spec 002 X1 a X11): emisión con folio, copia de los datos de quien prescribe, PDF.

Una receta emitida no se edita (X6): se cancela con motivo y se emite otra con folio nuevo. La base
lo hace cumplir (`proteger_receta`, `exigir_receta_en_emision`); el encabezado y sus medicamentos
entran en la misma transacción, así que aquí ninguna función confirma: lo hace la ruta.

Este módulo no importa nada de IA (X9, `receta_no_importa_proveedores_de_ia`).
"""

import hashlib
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.acceso import Consultorio, Usuario
from app.models.agenda import Paciente
from app.models.cobros import LlaveIdempotencia
from app.models.expediente import Consulta, Receta, RecetaFrecuente, RecetaMedicamento
from app.services import bitacora, pdf
from app.services.auth import UsuarioSesion

CAMPOS = ("generico", "presentacion", "dosis", "via", "frecuencia", "duracion")
HUSO = ZoneInfo("America/Mexico_City")


class NoEncontrada(Exception):
    pass


class NoEsAutor(Exception):
    """La consulta, la receta o la receta frecuente son de otro médico."""


class ConsultaDescartada(Exception):
    pass


class YaCancelada(Exception):
    pass


class LlaveReutilizada(Exception):
    """La Idempotency-Key ya se usó en otra petición."""


class NombreRepetido(Exception):
    pass


class FaltanDatos(Exception):
    """X4: a quien prescribe le falta algo que el PDF debe llevar."""

    def __init__(self, faltan: list[str]):
        self.faltan = faltan


# --- Datos de quien prescribe y del paciente ----------------------------------------------------


def _lleno(valor: str | None) -> str | None:
    return valor.strip() if valor and valor.strip() else None


def datos_del_emisor(db: Session, quien: UsuarioSesion) -> dict:
    """X3 y X4: nombre, cédula, institución y domicilio; sin uno de ellos no se emite."""
    usuario = db.scalar(
        select(Usuario).where(
            Usuario.id == quien.id, Usuario.consultorio_id == quien.consultorio_id
        )
    )
    domicilio = db.scalar(
        select(Consultorio.domicilio).where(Consultorio.id == quien.consultorio_id)
    )
    emisor = {
        "nombre": _lleno(usuario.nombre if usuario else None),
        "cedula": _lleno(usuario.cedula if usuario else None),
        "institucion": _lleno(usuario.institucion_titulo if usuario else None),
        "domicilio": _lleno(domicilio),
    }
    faltan = [campo for campo, valor in emisor.items() if valor is None]
    if faltan:
        raise FaltanDatos(faltan)
    return emisor


def _consulta_propia(db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID) -> Consulta:
    """X1: la receta es de una consulta del médico que la emite."""
    consulta = db.scalar(
        select(Consulta).where(
            Consulta.id == consulta_id, Consulta.consultorio_id == quien.consultorio_id
        )
    )
    if consulta is None:
        raise NoEncontrada
    if consulta.medico_id != quien.id:
        raise NoEsAutor
    if consulta.estado == "descartada":
        raise ConsultaDescartada
    return consulta


def _paciente(db: Session, quien: UsuarioSesion, consulta: Consulta) -> dict:
    nombre = db.scalar(
        select(Paciente.nombre).where(
            Paciente.id == consulta.paciente_id, Paciente.consultorio_id == quien.consultorio_id
        )
    )
    if nombre is None:
        raise NoEncontrada
    return {"nombre": nombre}


def _fecha(momento: datetime) -> str:
    """En hora de México: de noche, UTC ya es «mañana»."""
    return momento.astimezone(HUSO).strftime("%d/%m/%Y")


def _medicamentos(medicamentos: list[dict]) -> list[dict]:
    return [{campo: m[campo] for campo in CAMPOS} for m in medicamentos]


def vista_previa(
    db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID, medicamentos: list[dict]
) -> dict:
    """Lo que se imprimiría hoy, sin emitir nada: se ve la receta antes de gastar un folio."""
    consulta = _consulta_propia(db, quien, consulta_id)
    return {
        "folio": None,
        "fecha": _fecha(datetime.now(HUSO)),
        "emisor": datos_del_emisor(db, quien),
        "paciente": _paciente(db, quien, consulta),
        "medicamentos": _medicamentos(medicamentos),
    }


# --- Emisión ------------------------------------------------------------------------------------


def _candado(db: Session, consultorio_id: uuid.UUID) -> None:
    """Un solo emisor a la vez por consultorio, hasta el commit: ni dos folios iguales ni dos
    reintentos con la misma llave que se pisen."""
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"folio-receta:{consultorio_id}"},
    )


def _siguiente_folio(db: Session, consultorio_id: uuid.UUID) -> str:
    """`REC-000123`, consecutivo por consultorio (con el candado de `_candado` ya tomado)."""
    ultimo = db.scalar(
        text(
            "SELECT coalesce(max(substring(folio from 5)::int), 0) FROM recetas "
            "WHERE consultorio_id = :c"
        ),
        {"c": consultorio_id},
    )
    return f"REC-{ultimo + 1:06d}"


def _huella(consulta_id: uuid.UUID, medicamentos: list[dict]) -> str:
    canonico = json.dumps(["receta", str(consulta_id), medicamentos], sort_keys=True)
    return hashlib.sha256(canonico.encode()).hexdigest()


def _previa(
    db: Session, quien: UsuarioSesion, llave: uuid.UUID | None, huella: str
) -> uuid.UUID | None:
    """La receta que creó la primera vez esta misma petición; otra petición con la llave, conflicto."""
    if llave is None:
        return None
    previa = db.scalar(
        select(LlaveIdempotencia).where(
            LlaveIdempotencia.consultorio_id == quien.consultorio_id,
            LlaveIdempotencia.llave == str(llave),
        )
    )
    if previa is None:
        return None
    if previa.huella != huella or previa.operacion != "receta" or previa.usuario_id != quien.id:
        raise LlaveReutilizada
    return previa.recurso_id


def emitir(
    db: Session,
    quien: UsuarioSesion,
    consulta_id: uuid.UUID,
    medicamentos: list[dict],
    llave: uuid.UUID | None = None,
) -> tuple[Receta, list[RecetaMedicamento], bool]:
    """X1, X4, X7: guarda una copia de los datos de quien prescribe y del paciente, de modo que
    reimprimir dé lo mismo aunque el perfil cambie después.

    Con `llave`, repetir la misma petición (por ejemplo tras perder la respuesta) devuelve la
    receta ya emitida en lugar de crear otra. El último valor dice si se creó ahora."""
    consulta = _consulta_propia(db, quien, consulta_id)
    medicamentos = _medicamentos(medicamentos)
    huella = _huella(consulta.id, medicamentos)
    _candado(db, quien.consultorio_id)
    ya = _previa(db, quien, llave, huella)
    if ya is not None:
        receta, renglones = leer(db, quien.consultorio_id, ya)
        return receta, renglones, False
    emisor = datos_del_emisor(db, quien)
    paciente = _paciente(db, quien, consulta)
    receta_id = uuid.uuid4()
    # La cuenta de la aplicación no puede escribir ni `estado` ni los datos de la cancelación al
    # insertar: se manda solo lo que se concede, y la base pone el resto.
    db.execute(
        insert(Receta).values(
            id=receta_id,
            consultorio_id=quien.consultorio_id,
            folio=_siguiente_folio(db, quien.consultorio_id),
            consulta_id=consulta.id,
            paciente_id=consulta.paciente_id,
            medico_id=quien.id,
            copia_emisor=emisor,
            copia_paciente=paciente,
        )
    )
    receta = db.scalars(select(Receta).where(Receta.id == receta_id)).one()
    renglones = [
        RecetaMedicamento(
            id=uuid.uuid4(),
            consultorio_id=quien.consultorio_id,
            receta_id=receta.id,
            orden=i,
            **medicamento,
        )
        for i, medicamento in enumerate(medicamentos, start=1)
    ]
    db.add_all(renglones)
    if llave is not None:
        db.add(
            LlaveIdempotencia(
                consultorio_id=quien.consultorio_id,
                usuario_id=quien.id,
                llave=str(llave),
                operacion="receta",
                huella=huella,
                recurso_id=receta.id,
            )
        )
    db.flush()
    bitacora.registrar(db, quien, "receta.emitida", "receta", receta.id)
    return receta, renglones, True


def _renglones(db: Session, receta: Receta) -> list[RecetaMedicamento]:
    return list(
        db.scalars(
            select(RecetaMedicamento)
            .where(
                RecetaMedicamento.receta_id == receta.id,
                RecetaMedicamento.consultorio_id == receta.consultorio_id,
            )
            .order_by(RecetaMedicamento.orden)
        )
    )


def leer(
    db: Session, consultorio_id: uuid.UUID, receta_id: uuid.UUID
) -> tuple[Receta, list[RecetaMedicamento]]:
    receta = db.scalar(
        select(Receta).where(Receta.id == receta_id, Receta.consultorio_id == consultorio_id)
    )
    if receta is None:
        raise NoEncontrada
    return receta, _renglones(db, receta)


def listar(
    db: Session, consultorio_id: uuid.UUID, consulta_id: uuid.UUID | None, limite: int = 50
) -> list[Receta]:
    consulta = select(Receta).where(Receta.consultorio_id == consultorio_id)
    if consulta_id is not None:
        consulta = consulta.where(Receta.consulta_id == consulta_id)
    return list(db.scalars(consulta.order_by(Receta.emitida_en.desc(), Receta.id).limit(limite)))


def cancelar(db: Session, quien: UsuarioSesion, receta_id: uuid.UUID, motivo: str) -> Receta:
    """X6: la receta emitida solo se cancela, con fecha y motivo. El folio no se reutiliza."""
    receta = db.scalar(
        select(Receta)
        .where(Receta.id == receta_id, Receta.consultorio_id == quien.consultorio_id)
        .with_for_update()
    )
    if receta is None:
        raise NoEncontrada
    if receta.medico_id != quien.id:
        raise NoEsAutor
    if receta.estado != "emitida":
        raise YaCancelada
    receta.estado = "cancelada"
    receta.cancelada_en = func.now()
    receta.motivo_cancelacion = motivo
    db.flush()
    db.refresh(receta)
    bitacora.registrar(db, quien, "receta.cancelada", "receta", receta.id)
    return receta


# --- PDF ----------------------------------------------------------------------------------------


def documento(receta: Receta, renglones: list[RecetaMedicamento]) -> str:
    """El HTML de la receta, solo con la copia de la emisión y los renglones guardados."""
    filas = "".join(
        "<tr>"
        + "".join(
            f'<td class="celda">{pdf.escapar(pdf.partir_palabras(getattr(m, campo)))}</td>'
            for campo in CAMPOS
        )
        + "</tr>"
        for m in renglones
    )
    emisor, paciente = receta.copia_emisor, receta.copia_paciente
    marca = (
        pdf.Html('<div class="marca">CANCELADA</div><br/>')
        if receta.estado == "cancelada"
        else pdf.Html("")
    )
    return pdf.render(
        "receta",
        emisor_nombre=emisor["nombre"],
        emisor_cedula=emisor["cedula"],
        emisor_institucion=emisor["institucion"],
        emisor_domicilio=emisor["domicilio"],
        folio=receta.folio,
        fecha=_fecha(receta.emitida_en),
        marca=marca,
        paciente_nombre=paciente["nombre"],
        filas=pdf.Html(filas),
    )


def pdf_de(db: Session, quien: UsuarioSesion, receta_id: uuid.UUID) -> tuple[Receta, bytes]:
    receta, renglones = leer(db, quien.consultorio_id, receta_id)
    contenido = pdf.html_a_pdf(documento(receta, renglones))
    bitacora.registrar(db, quien, "receta.descargada", "receta", receta.id)
    return receta, contenido


# --- Recetas frecuentes (X8) --------------------------------------------------------------------


def _frecuente_propia(
    db: Session, quien: UsuarioSesion, frecuente_id: uuid.UUID
) -> RecetaFrecuente:
    frecuente = db.scalar(
        select(RecetaFrecuente).where(
            RecetaFrecuente.id == frecuente_id,
            RecetaFrecuente.consultorio_id == quien.consultorio_id,
            RecetaFrecuente.medico_id == quien.id,
        )
    )
    if frecuente is None:
        raise NoEncontrada
    return frecuente


def frecuentes(db: Session, quien: UsuarioSesion) -> list[RecetaFrecuente]:
    return list(
        db.scalars(
            select(RecetaFrecuente)
            .where(
                RecetaFrecuente.consultorio_id == quien.consultorio_id,
                RecetaFrecuente.medico_id == quien.id,
            )
            .order_by(RecetaFrecuente.nombre)
        )
    )


def leer_frecuente(db: Session, quien: UsuarioSesion, frecuente_id: uuid.UUID) -> RecetaFrecuente:
    return _frecuente_propia(db, quien, frecuente_id)


def crear_frecuente(
    db: Session, quien: UsuarioSesion, nombre: str, medicamentos: list[dict]
) -> RecetaFrecuente:
    frecuente = RecetaFrecuente(
        id=uuid.uuid4(),
        consultorio_id=quien.consultorio_id,
        medico_id=quien.id,
        nombre=nombre,
        medicamentos=_medicamentos(medicamentos),
    )
    try:
        with db.begin_nested():
            db.add(frecuente)
            db.flush()
    except IntegrityError:
        raise NombreRepetido from None
    return frecuente


def actualizar_frecuente(
    db: Session,
    quien: UsuarioSesion,
    frecuente_id: uuid.UUID,
    nombre: str,
    medicamentos: list[dict],
) -> RecetaFrecuente:
    """Cambia solo la plantilla: las recetas ya emitidas guardaron sus propios renglones."""
    frecuente = _frecuente_propia(db, quien, frecuente_id)
    try:
        with db.begin_nested():
            frecuente.nombre = nombre
            frecuente.medicamentos = _medicamentos(medicamentos)
            db.flush()
    except IntegrityError:
        raise NombreRepetido from None
    return frecuente


def borrar_frecuente(db: Session, quien: UsuarioSesion, frecuente_id: uuid.UUID) -> None:
    db.delete(_frecuente_propia(db, quien, frecuente_id))
    db.flush()

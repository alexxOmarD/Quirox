"""Nota clínica (spec 002, N1 a N15): borrador → firmada, o borrador → descartada.

Una nota firmada no cambia: aquí se responde antes de intentarlo y la base lo rechaza de todos
modos (`proteger_nota_firmada`). Ninguna función confirma: lo hace la ruta.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.acceso import Usuario
from app.models.agenda import Cita, Paciente
from app.models.expediente import SIGNOS_VITALES, Adenda, Consulta
from app.services import bitacora, permisos
from app.services.auth import UsuarioSesion

SECCIONES = ("observaciones", "exploracion", "diagnosticos", "plan")


class NoEncontrada(Exception):
    """La nota, el paciente o la cita no existen en este consultorio."""


class NoEsAutor(Exception):
    """Solo quien escribió la nota la edita, la firma o la descarta."""


class YaCerrada(Exception):
    """La nota ya está firmada o descartada."""


class VersionVieja(Exception):
    """Alguien (u otra pestaña) guardó después de lo que se está viendo."""


class SinFirmar(Exception):
    """Una adenda solo va en una nota firmada."""


class Incompleta(Exception):
    def __init__(self, faltan: list[str]):
        super().__init__(", ".join(faltan))
        self.faltan = faltan


def calcular_imc(peso_kg: Decimal | None, talla_cm: Decimal | None) -> Decimal | None:
    """Peso entre talla al cuadrado, en metros, a un decimal. La mitad sube."""
    if peso_kg is None or talla_cm is None:
        return None
    imc = peso_kg * 10_000 / (talla_cm * talla_cm)
    return imc.quantize(Decimal("0.1"), ROUND_HALF_UP)


def _canonico(valor):
    """Un mismo valor se escribe siempre igual: 72.5 y 72.50, o la misma hora en otra zona."""
    if isinstance(valor, Decimal):
        return format(valor.normalize(), "f")
    if isinstance(valor, datetime):
        return valor.astimezone(UTC).isoformat(timespec="microseconds")
    if isinstance(valor, uuid.UUID):
        return str(valor)
    return valor


def huella(consulta: Consulta) -> str:
    """SHA-256 de lo que se firma: contenido, de quién es, quién firma y cuándo."""
    campos = (
        "id", "consultorio_id", "paciente_id", "medico_id", "cita_id", "firmada_por", "firmada_en",
        "imc", *SIGNOS_VITALES, *SECCIONES,
    )  # fmt: skip
    contenido = {campo: _canonico(getattr(consulta, campo)) for campo in campos}
    texto = json.dumps(contenido, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode()).hexdigest()


def _apartar(db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID) -> Consulta:
    consulta = db.scalar(
        select(Consulta)
        .where(Consulta.id == consulta_id, Consulta.consultorio_id == quien.consultorio_id)
        .with_for_update()
    )
    if consulta is None:
        raise NoEncontrada
    return consulta


def _exigir_autor(quien: UsuarioSesion, consulta: Consulta) -> None:
    if not permisos.puede_firmar(quien.rol, quien.id, consulta.medico_id):
        raise NoEsAutor


def _borrador_propio(db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID) -> Consulta:
    consulta = _apartar(db, quien, consulta_id)
    if consulta.estado != "borrador":
        raise YaCerrada
    _exigir_autor(quien, consulta)
    return consulta


def _escribir(consulta: Consulta, signos: dict, secciones: dict) -> None:
    for campo, valor in (signos | secciones).items():
        setattr(consulta, campo, valor)
    consulta.imc = calcular_imc(consulta.peso_kg, consulta.talla_cm)


def crear(
    db: Session,
    quien: UsuarioSesion,
    paciente_id: uuid.UUID,
    cita_id: uuid.UUID | None,
    signos: dict,
    secciones: dict,
) -> Consulta:
    paciente = db.scalar(
        select(Paciente.id).where(
            Paciente.id == paciente_id, Paciente.consultorio_id == quien.consultorio_id
        )
    )
    if paciente is None:
        raise NoEncontrada
    if cita_id is not None:
        cita = db.scalar(
            select(Cita.id).where(
                Cita.id == cita_id,
                Cita.consultorio_id == quien.consultorio_id,
                Cita.paciente_id == paciente_id,
            )
        )
        if cita is None:
            raise NoEncontrada
    consulta = Consulta(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, paciente_id=paciente_id,
        medico_id=quien.id, cita_id=cita_id,
    )  # fmt: skip
    _escribir(consulta, signos, secciones)
    db.add(consulta)
    db.flush()
    return consulta


def guardar(
    db: Session,
    quien: UsuarioSesion,
    consulta_id: uuid.UUID,
    version: int,
    signos: dict,
    secciones: dict,
) -> Consulta:
    """Cambia solo lo que se manda, y solo si parte de la última versión (N13)."""
    consulta = _borrador_propio(db, quien, consulta_id)
    if consulta.version != version:
        # El mismo guardado otra vez: llegó, pero la respuesta se perdió en el camino.
        if all(getattr(consulta, campo) == v for campo, v in (signos | secciones).items()):
            return consulta
        raise VersionVieja
    _escribir(consulta, signos, secciones)
    consulta.version += 1
    db.flush()
    db.refresh(consulta)  # 72.5 se responde como se lee después: 72.50
    return consulta


def _faltantes(consulta: Consulta) -> list[str]:
    """{mínimo para firmar} de la spec 002, sin verificar con el médico piloto."""
    faltan = []
    if not consulta.diagnosticos:
        faltan.append("diagnosticos")
    if not (consulta.observaciones or consulta.exploracion):
        faltan.append("observaciones o exploracion")
    if not consulta.plan:
        faltan.append("plan")
    return faltan


def firmar(
    db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID, version: int | None
) -> Consulta:
    consulta = _apartar(db, quien, consulta_id)
    _exigir_autor(quien, consulta)
    if consulta.estado == "firmada":
        return consulta  # N9: vale la primera firma
    if consulta.estado != "borrador":
        raise YaCerrada
    if version is not None and version != consulta.version:
        raise VersionVieja
    if faltan := _faltantes(consulta):
        raise Incompleta(faltan)
    consulta.estado = "firmada"
    consulta.firmada_por = quien.id
    consulta.firmada_en = datetime.now(UTC)
    consulta.huella_sha256 = huella(consulta)
    bitacora.registrar(db, quien, "nota_firmada", "consulta", consulta.id)
    db.flush()
    db.refresh(consulta)  # la fecha se responde igual ahora que al volver a leerla
    return consulta


def descartar(db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID) -> Consulta:
    consulta = _borrador_propio(db, quien, consulta_id)
    consulta.estado = "descartada"
    bitacora.registrar(db, quien, "borrador_descartado", "consulta", consulta.id)
    db.flush()
    return consulta


def agregar_adenda(db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID, texto: str) -> Adenda:
    consulta = _apartar(db, quien, consulta_id)
    if consulta.estado != "firmada":
        raise SinFirmar
    adenda = Adenda(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, consulta_id=consulta.id,
        autor_id=quien.id, texto=texto,
    )  # fmt: skip
    db.add(adenda)
    db.flush()
    bitacora.registrar(
        db, quien, "adenda_creada", "consulta", consulta.id, datos={"adenda_id": adenda.id}
    )
    return adenda


def adendas_de(db: Session, consulta: Consulta) -> list[tuple[Adenda, str]]:
    filas = db.execute(
        select(Adenda, Usuario.nombre)
        .join(
            Usuario,
            (Usuario.id == Adenda.autor_id) & (Usuario.consultorio_id == Adenda.consultorio_id),
        )
        .where(Adenda.consultorio_id == consulta.consultorio_id, Adenda.consulta_id == consulta.id)
        .order_by(Adenda.creada_en, Adenda.id)
    )
    return [tuple(f) for f in filas]


def _con_nombres(consultorio_id: uuid.UUID):
    return (
        select(Consulta, Paciente.nombre, Usuario.nombre)
        .join(
            Paciente,
            (Paciente.id == Consulta.paciente_id)
            & (Paciente.consultorio_id == Consulta.consultorio_id),
        )
        .join(
            Usuario,
            (Usuario.id == Consulta.medico_id)
            & (Usuario.consultorio_id == Consulta.consultorio_id),
        )
        .where(Consulta.consultorio_id == consultorio_id)
    )


def leer(
    db: Session, consultorio_id: uuid.UUID, consulta_id: uuid.UUID
) -> tuple[Consulta, str, str]:
    """La nota con el nombre del paciente y el de su médico."""
    fila = db.execute(_con_nombres(consultorio_id).where(Consulta.id == consulta_id)).first()
    if fila is None:
        raise NoEncontrada
    return tuple(fila)


def historial(
    db: Session, consultorio_id: uuid.UUID, paciente_id: uuid.UUID | None, limite: int
) -> list[tuple[Consulta, str, str]]:
    """De la más reciente a la más vieja, sin las descartadas (N14)."""
    consulta = _con_nombres(consultorio_id).where(Consulta.estado != "descartada")
    if paciente_id is not None:
        consulta = consulta.where(Consulta.paciente_id == paciente_id)
    filas = db.execute(consulta.order_by(Consulta.creada_en.desc(), Consulta.id).limit(limite))
    return [tuple(f) for f in filas]

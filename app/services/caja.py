"""Caja y corte diario por forma de pago (QRX-023, spec 003 §K).

El esperado nunca se captura: sale de sumar los pagos y reversos del día, más el fondo en efectivo.
Al cerrar se guarda el acta (esperado, contado y diferencia por forma). Desde ese momento el día no
admite apertura, pagos ni reversos, así que recalcularlo siempre da lo mismo.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.agenda import Paciente
from app.models.cobros import FORMAS_PAGO, CajaApertura, Corte, CorteForma, Pago
from app.services import bitacora
from app.services.auth import UsuarioSesion
from app.services.libro import HUSO, Rechazo, _tomar, candado_de_caja


@dataclass
class Dia:
    """Un día de caja: lo que entró, lo que debería haber y, si ya se cerró, el acta."""

    fecha: date
    hoy: date
    apertura: CajaApertura | None = None
    corte: Corte | None = None
    acta: dict[str, CorteForma] = field(default_factory=dict)
    pagos: list[Pago] = field(default_factory=list)
    pacientes: dict[uuid.UUID, str] = field(default_factory=dict)

    @property
    def fondo(self) -> int:
        return self.apertura.fondo_centavos if self.apertura else 0

    @property
    def version(self) -> str:
        """Cambia con cada movimiento o apertura: los pagos solo se agregan."""
        return f"{len(self.pagos)}-{self.fondo if self.apertura else 'sin'}"

    def esperado(self) -> dict[str, int]:
        """K2. Puede ser negativo: un reverso de otro día sin fondo que lo cubra."""
        suma = dict.fromkeys(FORMAS_PAGO, 0) | {"efectivo": self.fondo}
        for pago in self.pagos:
            suma[pago.forma] += pago.monto_centavos
        return suma


def hoy(db: Session) -> date:
    return db.scalar(text("SELECT (now() AT TIME ZONE :z)::date"), {"z": HUSO})


def _exigir_no_futura(db: Session, fecha: date) -> date:
    actual = hoy(db)
    if fecha > actual:
        raise Rechazo(422, "fecha_futura", "ese día todavía no llega")
    return actual


def _leer(db: Session, quien: UsuarioSesion, fecha: date, actual: date) -> Dia:
    """Se llama con el candado de caja puesto: nadie cierra el día mientras se lee."""

    def del_dia(modelo):
        columna = modelo.fecha_caja if modelo is Pago else modelo.fecha
        return select(modelo).where(modelo.consultorio_id == quien.consultorio_id, columna == fecha)

    dia = Dia(fecha, actual)
    dia.corte = db.scalar(del_dia(Corte))
    dia.apertura = db.scalar(del_dia(CajaApertura))
    dia.pagos = list(db.scalars(del_dia(Pago).order_by(Pago.recibido_en, Pago.id)))
    if dia.corte is not None:
        filas = db.scalars(
            select(CorteForma).where(
                CorteForma.consultorio_id == quien.consultorio_id,
                CorteForma.corte_id == dia.corte.id,
            )
        )
        dia.acta = {f.forma: f for f in filas}
    pacientes = db.execute(
        select(Paciente.id, Paciente.nombre).where(
            Paciente.consultorio_id == quien.consultorio_id,
            Paciente.id.in_({p.paciente_id for p in dia.pagos}),
        )
    )
    dia.pacientes = {p.id: p.nombre for p in pacientes}
    return dia


def consultar(db: Session, quien: UsuarioSesion, fecha: date | None) -> Dia:
    """K8 a K10."""
    actual = _exigir_no_futura(db, fecha) if fecha else hoy(db)
    fecha = fecha or actual
    _tomar(db, candado_de_caja(quien.consultorio_id, fecha), compartido=True)
    return _leer(db, quien, fecha, actual)


def abrir(db: Session, quien: UsuarioSesion, fondo: int, fecha: date | None) -> Dia:
    """K1. En exclusivo y con el día abierto: un fondo tardío cambiaría un corte ya cerrado.

    `fecha` es el día que la persona tenía en pantalla: el fondo no se corrige, así que no se
    guarda en el siguiente si ya pasó la medianoche.
    """
    actual = hoy(db)
    if fecha is not None and fecha != actual:
        raise Rechazo(422, "cambio_el_dia", "la caja solo se abre en el día de hoy")
    _tomar(db, candado_de_caja(quien.consultorio_id, actual))
    dia = _leer(db, quien, actual, actual)
    if dia.corte is not None:
        raise Rechazo(409, "corte_cerrado", "la caja de hoy ya se cerró")
    if dia.apertura is not None:
        raise Rechazo(409, "caja_ya_abierta", "la caja de hoy ya tiene fondo")
    apertura = CajaApertura(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, fecha=actual, fondo_centavos=fondo,
        abierta_por=quien.id,
    )  # fmt: skip
    db.add(apertura)
    db.flush()
    bitacora.registrar(db, quien, "caja.abierta", "caja_apertura", apertura.id)
    dia.apertura = apertura
    return dia


def _por_forma(contado: Iterable[tuple[str, int]]) -> dict[str, int]:
    """Las cuatro formas, una vez cada una: lo que no se contó no es lo mismo que cero."""
    pares = list(contado)
    por_forma = dict(pares)
    if len(pares) != len(FORMAS_PAGO) or set(por_forma) != set(FORMAS_PAGO):
        raise Rechazo(
            422, "contado_incompleto", "escribe lo contado en cada forma de pago, una vez"
        )
    return por_forma


def cerrar(
    db: Session, quien: UsuarioSesion, fecha: date, contado: Iterable[tuple[str, int]],
    nota: str | None, version: str | None,
) -> Dia:  # fmt: skip
    """K3 a K5. En exclusivo: ningún pago entra al día mientras se cierra.

    `version` es la del corte que la persona tenía en pantalla. Cerrar no tiene vuelta atrás, así
    que si entró un movimiento que no vio, se le muestra antes de cerrar.
    """
    contado = _por_forma(contado)
    actual = _exigir_no_futura(db, fecha)
    _tomar(db, candado_de_caja(quien.consultorio_id, fecha))
    dia = _leer(db, quien, fecha, actual)
    if dia.corte is not None:
        raise Rechazo(409, "corte_cerrado", "ese corte ya se cerró")
    if version is not None and version != dia.version:
        raise Rechazo(409, "corte_cambio", "entró un movimiento; revisa el corte antes de cerrar")
    esperado = dia.esperado()
    diferencias = {f: contado[f] - esperado[f] for f in FORMAS_PAGO}
    if any(diferencias.values()) and nota is None:
        raise Rechazo(422, "falta_nota", "explica la diferencia en una nota")

    corte = Corte(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, fecha=fecha, cerrado_por=quien.id,
        nota=nota,
    )  # fmt: skip
    db.add(corte)
    db.flush()
    acta = {
        forma: CorteForma(
            id=uuid.uuid4(), consultorio_id=quien.consultorio_id, corte_id=corte.id, forma=forma,
            esperado_centavos=esperado[forma], contado_centavos=contado[forma],
            diferencia_centavos=diferencias[forma],
        )
        for forma in FORMAS_PAGO
    }  # fmt: skip
    db.add_all(acta.values())
    db.flush()
    bitacora.registrar(
        db, quien, "corte.cerrado", "corte", corte.id,
        datos={"con_diferencia": any(diferencias.values())},
    )  # fmt: skip
    dia.corte, dia.acta = corte, acta
    return dia

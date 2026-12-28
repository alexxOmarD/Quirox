"""Libro de cargos y pagos (QRX-022, spec 003 y ADR 0006).

Solo se agrega: corregir es insertar un movimiento contrario con motivo. Ningún saldo se guarda;
todos salen de sumar movimientos, en centavos enteros.

Regla de vigencia: una línea, un pago o una aplicación está vigente si no es un reverso ni ha sido
revertida. Solo un pago vigente paga, y solo una línea vigente recibe.

Toda escritura toma el candado del libro del paciente, y si mueve dinero toma antes el de la caja
del día. Ninguna función confirma: lo hace la ruta.
"""

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models.agenda import Caso, Paciente
from app.models.cobros import (
    PAGADORES,
    Aplicacion,
    Cargo,
    Corte,
    LineaCargo,
    LlaveIdempotencia,
    Pago,
    Tramite,
)
from app.models.expediente import Consulta, Documento
from app.services import bitacora, tiempo_real
from app.services.auth import UsuarioSesion

HUSO = "America/Mexico_City"
ESPERA_CANDADO = "5s"
MONTO_MAXIMO = 100_000_000_000
CONCEPTOS = {
    "aseguradora": "Pago de la aseguradora",
    "deducible": "Deducible",
    "coaseguro": "Coaseguro",
    "no_cubierto": "No cubierto por el seguro",
}


class NoEncontrado(Exception):
    """No existe o es de otro consultorio: se responde igual."""


class Rechazo(Exception):
    """La regla que no se cumple. `confirmar`: la bitácora del rechazo sí se guarda."""

    def __init__(
        self, estado: int, codigo: str, detalle: str, *, confirmar: bool = False, **extra: object
    ):
        super().__init__(codigo)
        self.estado, self.codigo, self.detalle = estado, codigo, detalle
        self.confirmar, self.extra = confirmar, extra


# --- Candados -----------------------------------------------------------------------------------
# El orden es siempre caja → libro. La caja (QRX-023) cierra el día con el mismo nombre en modo
# exclusivo, y los trámites (QRX-021) leen saldos con el del libro.


def candado_de_caja(consultorio_id: uuid.UUID, fecha: date) -> str:
    return f"caja:{consultorio_id}:{fecha.isoformat()}"


def candado_del_libro(paciente_id: uuid.UUID) -> str:
    return f"libro:{paciente_id}"


def _tomar(db: Session, nombre: str, *, compartido: bool = False) -> None:
    funcion = "pg_advisory_xact_lock_shared" if compartido else "pg_advisory_xact_lock"
    try:
        db.execute(text(f"SET LOCAL lock_timeout = '{ESPERA_CANDADO}'"))
        db.execute(text(f"SELECT {funcion}(hashtextextended(:k, 0))"), {"k": nombre})
    except OperationalError:
        db.rollback()
        raise Rechazo(503, "ocupado", "otra persona está registrando; inténtalo de nuevo") from None


def _abrir_caja_de_hoy(db: Session, quien: UsuarioSesion) -> date:
    """El día de caja en hora del consultorio, retenido para que no se cierre a la mitad."""
    hoy = db.scalar(text("SELECT (now() AT TIME ZONE :z)::date"), {"z": HUSO})
    _tomar(db, candado_de_caja(quien.consultorio_id, hoy), compartido=True)
    return hoy


def _exigir_dia_abierto(db: Session, quien: UsuarioSesion, hoy: date) -> None:
    cerrado = db.scalar(
        select(Corte.id).where(Corte.consultorio_id == quien.consultorio_id, Corte.fecha == hoy)
    )
    if cerrado is not None:
        raise Rechazo(409, "corte_cerrado", "la caja de hoy ya se cerró")


# --- Idempotencia -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Peticion:
    """Una petición con llave. La huella incluye qué se pide y sobre qué, no solo el cuerpo."""

    llave: uuid.UUID | None
    operacion: str
    huella: str

    @classmethod
    def de(
        cls, llave: uuid.UUID | None, operacion: str, cuerpo: dict, sobre: object = ""
    ) -> "Peticion":
        canonico = json.dumps([operacion, str(sobre), cuerpo], sort_keys=True, default=str)
        return cls(llave, operacion, hashlib.sha256(canonico.encode()).hexdigest())


def _ya_hecha(db: Session, quien: UsuarioSesion, peticion: Peticion) -> uuid.UUID | None:
    """El recurso que creó la primera vez que llegó esta misma petición."""
    if peticion.llave is None:
        return None
    previa = db.scalar(
        select(LlaveIdempotencia).where(
            LlaveIdempotencia.consultorio_id == quien.consultorio_id,
            LlaveIdempotencia.llave == str(peticion.llave),
        )
    )
    if previa is None:
        return None
    if previa.huella != peticion.huella:
        raise _llave_reutilizada()
    return previa.recurso_id


def _llave_reutilizada() -> Rechazo:
    return Rechazo(409, "llave_reutilizada", "esa llave ya se usó en otra petición")


def _anotar_llave(
    db: Session, quien: UsuarioSesion, peticion: Peticion, recurso_id: uuid.UUID
) -> None:
    if peticion.llave is None:
        return
    try:
        with db.begin_nested():
            db.add(
                LlaveIdempotencia(
                    consultorio_id=quien.consultorio_id, usuario_id=quien.id,
                    llave=str(peticion.llave), operacion=peticion.operacion,
                    huella=peticion.huella, recurso_id=recurso_id,
                )
            )  # fmt: skip
    except IntegrityError:
        # Dos peticiones iguales comparten candado y no llegan aquí: esta es de otro paciente.
        raise _llave_reutilizada() from None


# --- El libro de un paciente --------------------------------------------------------------------


def importe(linea: LineaCargo) -> int:
    return linea.cantidad * linea.precio_centavos


@dataclass
class Libro:
    """Todos los movimientos de un paciente, del más antiguo al más nuevo."""

    paciente_id: uuid.UUID
    cargos: list[Cargo] = field(default_factory=list)
    lineas: list[LineaCargo] = field(default_factory=list)
    pagos: list[Pago] = field(default_factory=list)
    aplicaciones: list[Aplicacion] = field(default_factory=list)

    def vigentes[M: (LineaCargo, Pago, Aplicacion)](self, movimientos: Iterable[M]) -> list[M]:
        todos = list(movimientos)
        revertidos = {m.revierte_id for m in (*self.lineas, *self.pagos, *self.aplicaciones)}
        return [m for m in todos if m.revierte_id is None and m.id not in revertidos]

    def vigente(self, movimiento: LineaCargo | Pago | Aplicacion) -> bool:
        return bool(self.vigentes([movimiento]))

    def _aplicado(self, columna: str) -> dict[uuid.UUID, int]:
        sumas: dict[uuid.UUID, int] = defaultdict(int)
        for a in self.aplicaciones:
            sumas[getattr(a, columna)] += a.monto_centavos
        return sumas

    def saldos_de_linea(self) -> dict[uuid.UUID, int]:
        """B4 y B5: importe menos lo aplicado; 0 si la línea no está vigente."""
        vivas, aplicado = {x.id for x in self.vigentes(self.lineas)}, self._aplicado("linea_id")
        return {x.id: importe(x) - aplicado[x.id] if x.id in vivas else 0 for x in self.lineas}

    def sin_aplicar(self) -> dict[uuid.UUID, int]:
        """Lo que cada pago vigente todavía tiene a favor."""
        vivos, aplicado = {p.id for p in self.vigentes(self.pagos)}, self._aplicado("pago_id")
        return {p.id: p.monto_centavos - aplicado[p.id] if p.id in vivos else 0 for p in self.pagos}

    def de_cargo(self, cargo_id: uuid.UUID) -> list[LineaCargo]:
        return sorted((x for x in self.lineas if x.cargo_id == cargo_id), key=lambda x: x.posicion)

    def por_responsable(self, lineas: Iterable[LineaCargo]) -> list[dict]:
        """Total y saldo sumando todas las filas: los reversos ya restan (ADR 0006)."""
        lineas, aplicado = list(lineas), self._aplicado("linea_id")
        filas = []
        for responsable in PAGADORES:
            suyas = [x for x in lineas if x.responsable == responsable]
            total = sum(importe(x) for x in suyas)
            filas.append(
                {
                    "responsable": responsable,
                    "total_centavos": total,
                    "saldo_centavos": total - sum(aplicado[x.id] for x in suyas),
                }
            )
        return filas

    def a_favor(self) -> list[dict]:
        """N3: pagos menos aplicaciones, por pagador."""
        libre = self.sin_aplicar()
        return [
            {"pagador": q, "saldo_centavos": sum(libre[p.id] for p in self.pagos if p.pagador == q)}
            for q in PAGADORES
        ]


def cargar(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> Libro:
    def filas(modelo, *orden):
        consulta = select(modelo).where(modelo.consultorio_id == quien.consultorio_id)
        if modelo is LineaCargo:
            consulta = consulta.join(Cargo, Cargo.id == LineaCargo.cargo_id)
        if modelo is Aplicacion:
            consulta = consulta.join(Pago, Pago.id == Aplicacion.pago_id)
        duenio = Pago if modelo in (Pago, Aplicacion) else Cargo
        return list(db.scalars(consulta.where(duenio.paciente_id == paciente_id).order_by(*orden)))

    return Libro(
        paciente_id,
        cargos=filas(Cargo, Cargo.creado_en, Cargo.id),
        lineas=filas(LineaCargo, LineaCargo.creada_en, LineaCargo.posicion, LineaCargo.id),
        pagos=filas(Pago, Pago.recibido_en, Pago.id),
        aplicaciones=filas(Aplicacion, Aplicacion.creada_en, Aplicacion.id),
    )


def _abrir_libro(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> Libro:
    """Con el candado puesto: nadie más escribe en este libro hasta confirmar."""
    _tomar(db, candado_del_libro(paciente_id))
    return cargar(db, quien, paciente_id)


def consultar(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> Libro:
    """Solo lectura. Espera a quien esté escribiendo: el libro se lee completo, nunca a la mitad."""
    _tomar(db, candado_del_libro(paciente_id), compartido=True)
    return cargar(db, quien, paciente_id)


# --- Lo que existe en este consultorio ----------------------------------------------------------


def _propio(db: Session, quien: UsuarioSesion, modelo, id_: uuid.UUID):
    fila = db.scalar(
        select(modelo).where(modelo.id == id_, modelo.consultorio_id == quien.consultorio_id)
    )
    if fila is None:
        raise NoEncontrado
    return fila


def paciente(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> Paciente:
    return _propio(db, quien, Paciente, paciente_id)


def cargo_y_libro(
    db: Session, quien: UsuarioSesion, cargo_id: uuid.UUID, *, escribir: bool = False
) -> tuple[Cargo, Libro]:
    cargo = _propio(db, quien, Cargo, cargo_id)
    abrir = _abrir_libro if escribir else consultar
    return cargo, abrir(db, quien, cargo.paciente_id)


def origenes(db: Session, quien: UsuarioSesion, paciente_id: uuid.UUID) -> list[dict]:
    """Las consultas y cirugías del paciente, de la más reciente a la más antigua."""
    consultas = db.scalars(
        select(Consulta).where(
            Consulta.consultorio_id == quien.consultorio_id,
            Consulta.paciente_id == paciente_id,
            Consulta.estado != "descartada",
        )
    )
    casos = db.scalars(
        select(Caso).where(
            Caso.consultorio_id == quien.consultorio_id, Caso.paciente_id == paciente_id
        )
    )
    filas = [
        {"tipo": "consulta", "id": c.id, "titulo": "Consulta", "fecha": c.creada_en}
        for c in consultas
    ] + [
        {"tipo": "cirugia", "id": c.id, "titulo": c.procedimiento, "fecha": c.fecha} for c in casos
    ]
    return sorted(filas, key=lambda f: f["fecha"], reverse=True)


def titulos_de_origen(
    db: Session, quien: UsuarioSesion, cargos: list[Cargo]
) -> dict[uuid.UUID, tuple[str, datetime]]:
    """B9: de qué es cada cargo. Aquí sí cuentan las consultas que después se descartaron."""
    ids = [c.origen_id for c in cargos]
    consultas = select(Consulta.id, Consulta.creada_en).where(
        Consulta.consultorio_id == quien.consultorio_id, Consulta.id.in_(ids)
    )
    casos = select(Caso.id, Caso.procedimiento, Caso.fecha).where(
        Caso.consultorio_id == quien.consultorio_id, Caso.id.in_(ids)
    )
    return {c.id: ("Consulta", c.creada_en) for c in db.execute(consultas)} | {
        c.id: (c.procedimiento, c.fecha) for c in db.execute(casos)
    }


# --- Aplicar pagos ------------------------------------------------------------------------------


def _aplicar(
    db: Session, quien: UsuarioSesion, libro: Libro, pago: Pago, linea: LineaCargo, monto: int
) -> None:
    aplicacion = Aplicacion(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, pago_id=pago.id, linea_id=linea.id,
        monto_centavos=monto, creada_por=quien.id,
    )  # fmt: skip
    db.add(aplicacion)
    libro.aplicaciones.append(aplicacion)


def _aplicar_en_orden(
    db: Session, quien: UsuarioSesion, libro: Libro, pago: Pago, lineas: list[LineaCargo]
) -> None:
    """P3 y N2: a las líneas vigentes de quien paga, en orden, hasta agotar el pago."""
    libre, saldos = libro.sin_aplicar()[pago.id], libro.saldos_de_linea()
    for linea in libro.vigentes(lineas):
        monto = min(libre, saldos[linea.id])
        if linea.responsable == pago.pagador and monto > 0:
            _aplicar(db, quien, libro, pago, linea, monto)
            libre -= monto


def _revisar_destinos(
    db: Session, quien: UsuarioSesion, libro: Libro, pagador: str, libre: int, destinos: list[dict]
) -> list[tuple[LineaCargo, int]]:
    """P2, P4 y B10. Suma lo pedido por línea: repetir una línea no evita su tope."""
    lineas, saldos = {x.id: x for x in libro.lineas}, libro.saldos_de_linea()
    elegidas = []
    for destino in destinos:
        linea, monto = lineas.get(destino["linea_id"]), destino["monto_centavos"]
        if linea is None:
            _propio(db, quien, LineaCargo, destino["linea_id"])
            raise Rechazo(422, "linea_de_otro_paciente", "esa línea es de otro paciente")
        if not libro.vigente(linea):
            raise Rechazo(422, "linea_no_vigente", "esa línea fue revertida")
        if linea.responsable != pagador:
            raise Rechazo(422, "pagador_no_coincide", "esa línea la paga alguien más")
        saldos[linea.id] -= monto
        if saldos[linea.id] < 0:
            raise Rechazo(422, "aplicacion_excede_saldo", "es más de lo que falta en esa línea")
        elegidas.append((linea, monto))
    if sum(monto for _, monto in elegidas) > libre:
        raise Rechazo(422, "aplicacion_excede_pago", "es más de lo que queda del pago")
    return elegidas


# --- Cargos -------------------------------------------------------------------------------------


def _nueva_linea(
    db: Session, quien: UsuarioSesion, libro: Libro, cargo: Cargo, **valores: object
) -> LineaCargo:
    ultima = max((x.posicion for x in libro.de_cargo(cargo.id)), default=0)
    linea = LineaCargo(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, cargo_id=cargo.id,
        posicion=ultima + 1, creada_por=quien.id, **valores,
    )  # fmt: skip
    db.add(linea)
    libro.lineas.append(linea)
    return linea


def _revertir_linea(
    db: Session, quien: UsuarioSesion, libro: Libro, cargo: Cargo, linea: LineaCargo, motivo: str
) -> None:
    _nueva_linea(
        db, quien, libro, cargo, concepto=linea.concepto, cantidad=-linea.cantidad,
        precio_centavos=linea.precio_centavos, responsable=linea.responsable,
        componente=linea.componente, revierte_id=linea.id, motivo=motivo,
    )  # fmt: skip


def crear_cargo(
    db: Session, quien: UsuarioSesion, llave: uuid.UUID | None, datos: dict
) -> tuple[uuid.UUID, bool]:
    """B1 y N2. Devuelve el cargo y si es nuevo."""
    peticion = Peticion.de(llave, "cargo", datos)
    if previa := _ya_hecha(db, quien, peticion):
        return previa, False
    paciente_id = paciente(db, quien, datos["paciente_id"]).id
    origen = _propio(
        db, quien, Consulta if datos["origen_tipo"] == "consulta" else Caso, datos["origen_id"]
    )
    if origen.paciente_id != paciente_id:
        raise Rechazo(422, "origen_de_otro_paciente", "esa consulta o cirugía es de otro paciente")
    libro = _abrir_libro(db, quien, paciente_id)
    if previa := _ya_hecha(db, quien, peticion):
        return previa, False
    cargo = Cargo(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, paciente_id=paciente_id,
        origen_tipo=datos["origen_tipo"], origen_id=origen.id, creado_por=quien.id,
    )  # fmt: skip
    _anotar_llave(db, quien, peticion, cargo.id)
    db.add(cargo)
    db.flush()
    lineas = [_nueva_linea(db, quien, libro, cargo, **x) for x in datos["lineas"]]
    db.flush()
    for pago in libro.vigentes(libro.pagos):
        if pago.pagador == "paciente":
            _aplicar_en_orden(db, quien, libro, pago, lineas)
    db.flush()
    bitacora.registrar(db, quien, "cargo.creado", "cargo", cargo.id)
    return cargo.id, True


def agregar_linea(
    db: Session, quien: UsuarioSesion, llave: uuid.UUID | None, cargo_id: uuid.UUID, datos: dict
) -> bool:
    peticion = Peticion.de(llave, "linea", datos, cargo_id)
    if _ya_hecha(db, quien, peticion):
        return False
    cargo, libro = cargo_y_libro(db, quien, cargo_id, escribir=True)
    if _ya_hecha(db, quien, peticion):
        return False
    linea = _nueva_linea(db, quien, libro, cargo, **datos)
    _anotar_llave(db, quien, peticion, linea.id)
    db.flush()
    bitacora.registrar(db, quien, "linea.agregada", "linea_cargo", linea.id)
    return True


def revertir_linea(
    db: Session, quien: UsuarioSesion, linea_id: uuid.UUID, motivo: str
) -> uuid.UUID:
    """B7 y B8. Devuelve el cargo."""
    linea = _propio(db, quien, LineaCargo, linea_id)
    cargo, libro = cargo_y_libro(db, quien, linea.cargo_id, escribir=True)
    if not libro.vigente(linea):
        raise Rechazo(409, "ya_revertido", "esa línea ya no está vigente")
    if any(a.linea_id == linea.id for a in libro.vigentes(libro.aplicaciones)):
        raise Rechazo(409, "linea_con_pagos", "esa línea tiene pagos; revierte primero el pago")
    _revertir_linea(db, quien, libro, cargo, linea, motivo)
    db.flush()
    bitacora.registrar(db, quien, "linea.revertida", "linea_cargo", linea.id)
    return cargo.id


# --- Pagos --------------------------------------------------------------------------------------


def normalizar(referencia: str | None) -> str | None:
    """Sin espacios de más y en mayúsculas; vacía cuenta como que no hay (D4)."""
    return " ".join((referencia or "").split()).upper() or None


def _avisar(db: Session, pago: Pago) -> None:
    """P6: solo ids; la pantalla vuelve a pedir el estado de cuenta."""
    tiempo_real.publicar(
        db,
        "pago.registrado",
        {
            "pago_id": str(pago.id),
            "paciente_id": str(pago.paciente_id),
            "es_reverso": pago.revierte_id is not None,
        },
    )


def registrar_pago(
    db: Session, quien: UsuarioSesion, llave: uuid.UUID, datos: dict
) -> tuple[Pago, bool]:
    """P1 a P6, D1 a D6 y K6. Devuelve el pago y si es nuevo."""
    peticion = Peticion.de(llave, "pago", datos)
    if previa := _ya_hecha(db, quien, peticion):
        return _propio(db, quien, Pago, previa), False
    paciente_id = paciente(db, quien, datos["paciente_id"]).id
    referencia = normalizar(datos["referencia"])
    if datos["forma"] != "efectivo" and referencia is None:
        raise Rechazo(422, "falta_referencia", "escribe la referencia del pago")
    comprobante = datos["comprobante_documento_id"]
    if comprobante and _propio(db, quien, Documento, comprobante).paciente_id != paciente_id:
        raise NoEncontrado

    hoy = _abrir_caja_de_hoy(db, quien)
    libro = _abrir_libro(db, quien, paciente_id)
    # Otra vez, ya con el candado: la misma petición pudo terminar mientras esperábamos.
    if previa := _ya_hecha(db, quien, peticion):
        return _propio(db, quien, Pago, previa), False
    _exigir_dia_abierto(db, quien, hoy)
    if referencia is not None:
        for otro in libro.vigentes(libro.pagos):
            if (otro.forma, otro.referencia_norm) == (datos["forma"], referencia):
                bitacora.registrar(db, quien, "pago.duplicado_rechazado", "pago", otro.id)
                raise Rechazo(
                    409, "pago_duplicado", "ese pago ya está registrado", confirmar=True,
                    pago_id=str(otro.id),
                )  # fmt: skip
    monto = datos["monto_centavos"]
    destinos = _revisar_destinos(
        db, quien, libro, datos["pagador"], monto, datos["aplicaciones"] or []
    )

    pago = Pago(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, paciente_id=paciente_id,
        pagador=datos["pagador"], forma=datos["forma"], monto_centavos=monto,
        referencia=datos["referencia"] if referencia else None, referencia_norm=referencia,
        comprobante_documento_id=comprobante, fecha_caja=hoy, recibido_por=quien.id,
    )  # fmt: skip
    _anotar_llave(db, quien, peticion, pago.id)
    db.add(pago)
    db.flush()
    libro.pagos.append(pago)
    if destinos:
        for linea, parte in destinos:
            _aplicar(db, quien, libro, pago, linea, parte)
    else:
        _aplicar_en_orden(db, quien, libro, pago, libro.lineas)
    db.flush()
    bitacora.registrar(db, quien, "pago.registrado", "pago", pago.id)
    _avisar(db, pago)
    return pago, True


def aplicar_pago(
    db: Session, quien: UsuarioSesion, llave: uuid.UUID | None, pago_id: uuid.UUID,
    destinos: list[dict],
) -> tuple[Pago, bool]:  # fmt: skip
    """N4: usa el saldo a favor de un pago vigente. No entra dinero, así que no toca la caja."""
    peticion = Peticion.de(llave, "aplicacion", {"aplicaciones": destinos}, pago_id)
    pago = _propio(db, quien, Pago, pago_id)
    libro = _abrir_libro(db, quien, pago.paciente_id)
    if _ya_hecha(db, quien, peticion):
        return pago, False
    if not libro.vigente(pago):
        raise Rechazo(422, "pago_no_vigente", "ese pago fue revertido")
    libre = libro.sin_aplicar()[pago.id]
    elegidas = _revisar_destinos(db, quien, libro, pago.pagador, libre, destinos)
    _anotar_llave(db, quien, peticion, pago.id)
    for linea, monto in elegidas:
        _aplicar(db, quien, libro, pago, linea, monto)
    db.flush()
    bitacora.registrar(db, quien, "pago.aplicado", "pago", pago.id)
    return pago, True


def _soltar(
    db: Session, quien: UsuarioSesion, libro: Libro, aplicaciones: list[Aplicacion]
) -> None:
    for a in aplicaciones:
        contraria = Aplicacion(
            id=uuid.uuid4(), consultorio_id=quien.consultorio_id, pago_id=a.pago_id,
            linea_id=a.linea_id, monto_centavos=-a.monto_centavos, revierte_id=a.id,
            creada_por=quien.id,
        )  # fmt: skip
        db.add(contraria)
        libro.aplicaciones.append(contraria)
    db.flush()


def revertir_pago(
    db: Session, quien: UsuarioSesion, llave: uuid.UUID, pago_id: uuid.UUID, motivo: str
) -> tuple[Pago, bool]:
    """P7: suelta lo aplicado y agrega el pago contrario, fechado en la caja de hoy."""
    peticion = Peticion.de(llave, "reverso", {"motivo": motivo}, pago_id)
    if previa := _ya_hecha(db, quien, peticion):
        return _propio(db, quien, Pago, previa), False
    pago = _propio(db, quien, Pago, pago_id)
    hoy = _abrir_caja_de_hoy(db, quien)
    libro = _abrir_libro(db, quien, pago.paciente_id)
    if previa := _ya_hecha(db, quien, peticion):
        return _propio(db, quien, Pago, previa), False
    if not libro.vigente(pago):
        raise Rechazo(409, "ya_revertido", "ese pago ya no está vigente")
    _exigir_dia_abierto(db, quien, hoy)
    suyas = [a for a in libro.vigentes(libro.aplicaciones) if a.pago_id == pago.id]
    reverso = Pago(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, paciente_id=pago.paciente_id,
        pagador=pago.pagador, forma=pago.forma, monto_centavos=-pago.monto_centavos,
        fecha_caja=hoy, recibido_por=quien.id, revierte_id=pago.id, motivo=motivo,
    )  # fmt: skip
    _anotar_llave(db, quien, peticion, reverso.id)
    _soltar(db, quien, libro, suyas)
    db.add(reverso)
    db.flush()
    bitacora.registrar(db, quien, "pago.revertido", "pago", pago.id)
    _avisar(db, reverso)
    return reverso, True


# --- Reparto de la aseguradora ------------------------------------------------------------------


def _componentes(tramite: Tramite | None, total: int) -> list[tuple[str, int]]:
    """Lo que autorizó la aseguradora, solo si suma exactamente el total del cargo."""
    # En `reembolso` la aseguradora le paga al paciente: el reparto es solo informativo (spec 003).
    if tramite is not None and tramite.estado == "autorizado" and tramite.modalidad != "reembolso":
        montos = (
            tramite.autorizado_centavos, tramite.deducible_centavos, tramite.coaseguro_centavos,
            tramite.aseguradora_paga_centavos, tramite.paciente_paga_centavos,
        )  # fmt: skip
        if None not in montos:
            autorizado, deducible, coaseguro, aseguradora, del_paciente = montos
            deducible = min(deducible, autorizado)
            no_cubierto = total - autorizado
            cuadra = (
                no_cubierto >= 0
                and aseguradora + del_paciente == total
                and del_paciente == deducible + coaseguro + no_cubierto
            )
            if cuadra:
                return [
                    ("aseguradora", aseguradora),
                    ("deducible", deducible),
                    ("coaseguro", coaseguro),
                    ("no_cubierto", no_cubierto),
                ]
    raise Rechazo(
        409,
        "condicion_no_cumplida",
        "el trámite no está autorizado, es por reembolso o no suma el total",
    )


def aplicar_reparto(db: Session, quien: UsuarioSesion, cargo_id: uuid.UUID) -> None:
    """F5 a F7: cambia las líneas vigentes por lo que paga cada quien, sin perder lo ya pagado."""
    cargo, libro = cargo_y_libro(db, quien, cargo_id, escribir=True)
    tramite = db.scalar(
        select(Tramite).where(
            Tramite.consultorio_id == quien.consultorio_id, Tramite.cargo_id == cargo.id
        )
    )
    vigentes = libro.vigentes(libro.de_cargo(cargo.id))
    componentes = _componentes(tramite, sum(importe(x) for x in vigentes))
    nuevas = [(nombre, monto) for nombre, monto in componentes if monto > 0]
    if [(x.componente, importe(x)) for x in vigentes] == nuevas:
        return  # F6: ya está aplicado

    ids = {x.id for x in vigentes}
    aplicadas = [a for a in libro.vigentes(libro.aplicaciones) if a.linea_id in ids]
    liberados = {a.pago_id for a in aplicadas}
    if any(p.id in liberados and p.pagador == "aseguradora" for p in libro.pagos):
        raise Rechazo(
            409, "pago_de_aseguradora_previo", "la aseguradora ya pagó; revierte primero ese pago"
        )
    _soltar(db, quien, libro, aplicadas)
    for linea in vigentes:
        _revertir_linea(db, quien, libro, cargo, linea, "Reparto de la aseguradora")
    lineas = [
        _nueva_linea(
            db, quien, libro, cargo, concepto=CONCEPTOS[nombre], cantidad=1, precio_centavos=monto,
            responsable="aseguradora" if nombre == "aseguradora" else "paciente", componente=nombre,
        )
        for nombre, monto in nuevas
    ]  # fmt: skip
    db.flush()
    for pago in libro.pagos:
        if pago.id in liberados:
            _aplicar_en_orden(db, quien, libro, pago, lineas)
    db.flush()
    bitacora.registrar(db, quien, "reparto.aplicado", "cargo", cargo.id)

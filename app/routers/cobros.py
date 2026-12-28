"""Cargos, pagos y estado de cuenta (QRX-022, spec 003). Dinero en centavos enteros."""

import functools
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import (
    BaseModel,
    Field,
    StrictInt,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy import select

from app.deps import BaseDatos, UsuarioActual, requiere
from app.models.acceso import Usuario
from app.models.cobros import Cargo, Pago
from app.schemas.base import Entrada, Id, Pagador
from app.schemas.cobros import (
    AplicacionCrear,
    AplicacionLeer,
    CargoCrear,
    CargoLeer,
    LineaCrear,
    LineaLeer,
    PagoCrear,
    PagoLeer,
    SaldoResponsable,
)
from app.services import libro

router = APIRouter(prefix="/api", tags=["cobros"])

RENGLONES = 100
Llave = Annotated[str | None, Header(alias="Idempotency-Key")]
Corto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Motivo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


# --- Entradas: las del contrato con los topes de la spec 003 ------------------------------------


class SinNul(BaseModel):
    """PostgreSQL no guarda el byte NUL: se rechaza aquí y no como una falla del servidor."""

    @field_validator("*")
    @classmethod
    def _sin_nul(cls, valor: object) -> object:
        if isinstance(valor, str) and "\x00" in valor:
            raise ValueError("el texto tiene un carácter no permitido")
        return valor


class LineaNueva(SinNul, LineaCrear):
    concepto: Corto
    cantidad: Annotated[StrictInt, Field(gt=0, le=1000)]

    @model_validator(mode="after")
    def _importe_con_tope(self) -> "LineaNueva":
        if self.cantidad * self.precio_centavos > libro.MONTO_MAXIMO:
            raise ValueError("el importe es demasiado grande")
        return self


class CargoNuevo(CargoCrear):
    lineas: list[LineaNueva] = Field(min_length=1, max_length=RENGLONES)


class PagoNuevo(SinNul, PagoCrear):
    monto_centavos: Annotated[StrictInt, Field(gt=0, le=libro.MONTO_MAXIMO)]
    aplicaciones: list[AplicacionCrear] | None = Field(default=None, max_length=RENGLONES)


class AplicacionesNuevas(Entrada):
    aplicaciones: list[AplicacionCrear] = Field(min_length=1, max_length=RENGLONES)


class Reverso(SinNul, Entrada):
    motivo: Motivo


# --- Salidas: las del contrato y quién hizo cada movimiento (B9) --------------------------------


class LineaDetalle(LineaLeer):
    vigente: bool
    saldo_centavos: int
    motivo: str | None
    registrada_por: str
    creada_en: datetime


class AplicacionDetalle(AplicacionLeer):
    registrada_por: str
    creada_en: datetime


class CargoDetalle(CargoLeer):
    origen_titulo: str
    origen_fecha: datetime
    creado_en: datetime
    lineas: list[LineaDetalle]
    aplicaciones: list[AplicacionDetalle]


class PagoDetalle(PagoLeer):
    recibido_por_nombre: str
    motivo: str | None


class PagoDeCuenta(PagoDetalle):
    vigente: bool
    sin_aplicar_centavos: int


class SaldoAFavor(BaseModel):
    pagador: Pagador
    saldo_centavos: int


class PacienteDeCuenta(BaseModel):
    id: Id
    nombre: str


class Origen(BaseModel):
    """Una consulta o cirugía que se puede cobrar."""

    tipo: Literal["consulta", "cirugia"]
    id: Id
    titulo: str
    fecha: datetime
    cobrado: bool


class EstadoDeCuenta(BaseModel):
    paciente: PacienteDeCuenta
    saldo_centavos: int
    por_responsable: list[SaldoResponsable]
    a_favor: list[SaldoAFavor]
    cargos: list[CargoDetalle]
    pagos: list[PagoDeCuenta]
    origenes: list[Origen]


# --- Piezas -------------------------------------------------------------------------------------


def _error(estado: int, codigo: str, detalle: str, **extra: object) -> JSONResponse:
    return JSONResponse({"codigo": codigo, "detalle": detalle, **extra}, estado)


def _atender(funcion):
    """Convierte lo que rechaza el libro en `{codigo, detalle}`, sin datos del paciente."""

    @functools.wraps(funcion)
    def interior(*args, db: BaseDatos, **kwargs):
        try:
            return funcion(*args, db=db, **kwargs)
        except libro.NoEncontrado:
            raise HTTPException(404, "no encontrado") from None
        except libro.Rechazo as r:
            if r.confirmar:
                db.commit()
            return _error(r.estado, r.codigo, r.detalle, **r.extra)

    return interior


def _llave(valor: str | None, *, obligatoria: bool) -> uuid.UUID | None:
    if valor is None and not obligatoria:
        return None
    try:
        return uuid.UUID(valor or "")
    except ValueError:
        raise libro.Rechazo(
            400, "falta_llave", "la petición necesita una Idempotency-Key"
        ) from None


def _nombres(db: BaseDatos, usuario: UsuarioActual) -> dict[uuid.UUID, str]:
    filas = db.execute(
        select(Usuario.id, Usuario.nombre).where(Usuario.consultorio_id == usuario.consultorio_id)
    )
    return {f.id: f.nombre for f in filas}


def _cargos(
    db: BaseDatos, usuario: UsuarioActual, cuenta: libro.Libro, cargos: list[Cargo]
) -> list[CargoDetalle]:
    nombres, saldos = _nombres(db, usuario), cuenta.saldos_de_linea()
    vigentes = {x.id for x in cuenta.vigentes(cuenta.lineas)}
    titulos = libro.titulos_de_origen(db, usuario, cargos)
    salida = []
    for cargo in cargos:
        lineas = cuenta.de_cargo(cargo.id)
        lugar = {x.id: x.posicion for x in lineas}
        aplicaciones = sorted(
            (a for a in cuenta.aplicaciones if a.linea_id in lugar),
            key=lambda a: (a.creada_en, lugar[a.linea_id]),
        )
        por_responsable = cuenta.por_responsable(lineas)
        titulo, fecha = titulos[cargo.origen_id]
        salida.append(
            CargoDetalle(
                id=cargo.id,
                paciente_id=cargo.paciente_id,
                origen_tipo=cargo.origen_tipo,
                origen_id=cargo.origen_id,
                origen_titulo=titulo,
                origen_fecha=fecha,
                creado_en=cargo.creado_en,
                lineas=[
                    LineaDetalle(
                        **LineaLeer.model_validate(x).model_dump(),
                        vigente=x.id in vigentes,
                        saldo_centavos=saldos[x.id],
                        motivo=x.motivo,
                        registrada_por=nombres[x.creada_por],
                        creada_en=x.creada_en,
                    )
                    for x in lineas
                ],
                aplicaciones=[
                    AplicacionDetalle(
                        **AplicacionLeer.model_validate(a).model_dump(),
                        registrada_por=nombres[a.creada_por],
                        creada_en=a.creada_en,
                    )
                    for a in aplicaciones
                ],
                total_centavos=sum(s["total_centavos"] for s in por_responsable),
                saldo_centavos=sum(s["saldo_centavos"] for s in por_responsable),
                por_responsable=por_responsable,
            )
        )
    return salida


def _cargo(db: BaseDatos, usuario: UsuarioActual, cargo_id: uuid.UUID) -> CargoDetalle:
    cargo, cuenta = libro.cargo_y_libro(db, usuario, cargo_id)
    return _cargos(db, usuario, cuenta, [cargo])[0]


def _pago(db: BaseDatos, usuario: UsuarioActual, pago: Pago) -> PagoDetalle:
    return PagoDetalle(
        **PagoLeer.model_validate(pago).model_dump(),
        recibido_por_nombre=_nombres(db, usuario)[pago.recibido_por],
        motivo=pago.motivo,
    )


# --- Cargos -------------------------------------------------------------------------------------


@router.post(
    "/cargos",
    status_code=201,
    response_model=CargoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "crear"))],
)
@_atender
def crear_cargo(
    datos: CargoNuevo, db: BaseDatos, usuario: UsuarioActual, respuesta: Response,
    llave: Llave = None,
):  # fmt: skip
    cargo_id, nuevo = libro.crear_cargo(
        db, usuario, _llave(llave, obligatoria=False), datos.model_dump()
    )
    respuesta.status_code = 201 if nuevo else 200
    detalle = _cargo(db, usuario, cargo_id)
    db.commit()
    return detalle


@router.get(
    "/cargos/{cargo_id}",
    response_model=CargoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "leer"))],
)
@_atender
def leer_cargo(cargo_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    return _cargo(db, usuario, cargo_id)


@router.post(
    "/cargos/{cargo_id}/lineas",
    status_code=201,
    response_model=CargoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "crear"))],
)
@_atender
def agregar_linea(
    cargo_id: uuid.UUID, datos: LineaNueva, db: BaseDatos, usuario: UsuarioActual,
    respuesta: Response, llave: Llave = None,
):  # fmt: skip
    nueva = libro.agregar_linea(
        db, usuario, _llave(llave, obligatoria=False), cargo_id, datos.model_dump()
    )
    respuesta.status_code = 201 if nueva else 200
    detalle = _cargo(db, usuario, cargo_id)
    db.commit()
    return detalle


@router.post(
    "/lineas/{linea_id}/revertir",
    status_code=201,
    response_model=CargoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "editar"))],
)
@_atender
def revertir_linea(linea_id: uuid.UUID, datos: Reverso, db: BaseDatos, usuario: UsuarioActual):
    detalle = _cargo(db, usuario, libro.revertir_linea(db, usuario, linea_id, datos.motivo))
    db.commit()
    return detalle


@router.post(
    "/cargos/{cargo_id}/reparto",
    response_model=CargoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "editar"))],
)
@_atender
def aplicar_reparto(cargo_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    libro.aplicar_reparto(db, usuario, cargo_id)
    detalle = _cargo(db, usuario, cargo_id)
    db.commit()
    return detalle


# --- Pagos --------------------------------------------------------------------------------------


@router.post(
    "/pagos",
    status_code=201,
    response_model=PagoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "crear"))],
)
@_atender
def registrar_pago(
    datos: PagoNuevo, db: BaseDatos, usuario: UsuarioActual, respuesta: Response,
    llave: Llave = None,
):  # fmt: skip
    pago, nuevo = libro.registrar_pago(
        db, usuario, _llave(llave, obligatoria=True), datos.model_dump()
    )
    respuesta.status_code = 201 if nuevo else 200
    detalle = _pago(db, usuario, pago)
    db.commit()
    return detalle


@router.post(
    "/pagos/{pago_id}/revertir",
    status_code=201,
    response_model=PagoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "editar"))],
)
@_atender
def revertir_pago(
    pago_id: uuid.UUID, datos: Reverso, db: BaseDatos, usuario: UsuarioActual,
    respuesta: Response, llave: Llave = None,
):  # fmt: skip
    reverso, nuevo = libro.revertir_pago(
        db, usuario, _llave(llave, obligatoria=True), pago_id, datos.motivo
    )
    respuesta.status_code = 201 if nuevo else 200
    detalle = _pago(db, usuario, reverso)
    db.commit()
    return detalle


@router.post(
    "/pagos/{pago_id}/aplicaciones",
    status_code=201,
    response_model=PagoDetalle,
    dependencies=[Depends(requiere("cargo_pago", "crear"))],
)
@_atender
def aplicar_pago(
    pago_id: uuid.UUID, datos: AplicacionesNuevas, db: BaseDatos, usuario: UsuarioActual,
    respuesta: Response, llave: Llave = None,
):  # fmt: skip
    pago, nuevo = libro.aplicar_pago(
        db, usuario, _llave(llave, obligatoria=False), pago_id,
        [a.model_dump() for a in datos.aplicaciones],
    )  # fmt: skip
    respuesta.status_code = 201 if nuevo else 200
    detalle = _pago(db, usuario, pago)
    db.commit()
    return detalle


# --- Estado de cuenta ---------------------------------------------------------------------------


@router.get(
    "/pacientes/{paciente_id}/estado-cuenta",
    response_model=EstadoDeCuenta,
    dependencies=[Depends(requiere("cargo_pago", "leer"))],
)
@_atender
def estado_de_cuenta(paciente_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    paciente = libro.paciente(db, usuario, paciente_id)
    cuenta = libro.consultar(db, usuario, paciente_id)
    por_responsable, libre = cuenta.por_responsable(cuenta.lineas), cuenta.sin_aplicar()
    vigentes = {p.id for p in cuenta.vigentes(cuenta.pagos)}
    cobrados = {c.origen_id for c in cuenta.cargos}
    nombres = _nombres(db, usuario)
    return EstadoDeCuenta(
        paciente=PacienteDeCuenta(id=paciente.id, nombre=paciente.nombre),
        saldo_centavos=sum(s["saldo_centavos"] for s in por_responsable),
        por_responsable=por_responsable,
        a_favor=cuenta.a_favor(),
        cargos=_cargos(db, usuario, cuenta, cuenta.cargos[::-1]),
        pagos=[
            PagoDeCuenta(
                **PagoLeer.model_validate(p).model_dump(),
                recibido_por_nombre=nombres[p.recibido_por],
                motivo=p.motivo,
                vigente=p.id in vigentes,
                sin_aplicar_centavos=libre[p.id],
            )
            for p in cuenta.pagos[::-1]
        ],
        origenes=[
            Origen(**o, cobrado=o["id"] in cobrados)
            for o in libro.origenes(db, usuario, paciente_id)
        ],
    )

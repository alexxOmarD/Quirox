"""Trámites de aseguradora (QRX-021, spec 003 E1–E8, F1–F8, checklist e informe)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import Field, StrictBool, StringConstraints

from app.deps import BaseDatos, UsuarioActual, requiere
from app.models.cobros import Tramite
from app.schemas.base import Centavos, Entrada, Id
from app.schemas.cobros import EstadoTramite, TramiteCrear
from app.services import pdf, tramites

router = APIRouter(prefix="/api", tags=["tramites"])

Folio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Nota = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class CoaseguroEntrada(Entrada):
    modo: Literal["monto", "pb"]
    valor: Centavos
    tope_centavos: Centavos | None = None


class MarcasEntrada(Entrada):
    informe_medico: StrictBool | None = None
    solicitud_pago_directo: StrictBool | None = None


class TransicionEntrada(Entrada):
    a: EstadoTramite
    nota: Nota | None = None
    folio: Folio | None = None
    cargo_id: Id | None = None
    autorizado_centavos: Centavos | None = None
    deducible_centavos: Centavos | None = Field(default=None)
    coaseguro: CoaseguroEntrada | None = None
    checklist: MarcasEntrada | None = None


def _json(estado: int, detalle: str, **extra: object) -> JSONResponse:
    return JSONResponse({"detail": detalle, **extra}, estado)


def _leer(db, quien, t: Tramite) -> dict:
    from sqlalchemy import select

    from app.models.cobros import TramiteHistorial

    historial = db.scalars(
        select(TramiteHistorial)
        .where(TramiteHistorial.consultorio_id == quien.consultorio_id,
               TramiteHistorial.tramite_id == t.id)
        .order_by(TramiteHistorial.en, TramiteHistorial.id)
    ).all()  # fmt: skip
    return {
        "id": str(t.id), "paciente_id": str(t.paciente_id), "caso_id": str(t.caso_id),
        "aseguradora": t.aseguradora, "modalidad": t.modalidad, "estado": t.estado,
        "folio": t.folio, "cargo_id": str(t.cargo_id) if t.cargo_id else None,
        "autorizado_centavos": t.autorizado_centavos,
        "deducible_centavos": t.deducible_centavos,
        "coaseguro_centavos": t.coaseguro_centavos,
        "aseguradora_paga_centavos": t.aseguradora_paga_centavos,
        "paciente_paga_centavos": t.paciente_paga_centavos, "version": t.version,
        "historial": [
            {"de": h.de, "a": h.a, "por": str(h.por), "en": h.en.isoformat(),
             "nota": h.nota, "datos": h.datos}
            for h in historial
        ],
    }  # fmt: skip


@router.post("/tramites", status_code=201, dependencies=[Depends(requiere("tramite", "crear"))])
def crear(datos: TramiteCrear, db: BaseDatos, usuario: UsuarioActual):
    try:
        t = tramites.crear(
            db, usuario, datos.paciente_id, datos.caso_id, datos.aseguradora, datos.modalidad
        )
    except tramites.NoEncontrado:
        return _json(404, "no encontrado")
    respuesta = _leer(db, usuario, t)
    db.commit()
    return JSONResponse(respuesta, 201)


@router.get("/tramites", dependencies=[Depends(requiere("tramite", "leer"))])
def listar(paciente_id: Id, db: BaseDatos, usuario: UsuarioActual):
    """Los trámites de un paciente, del más nuevo al más viejo (resumen, sin historial)."""
    from sqlalchemy import select

    from app.models.cobros import Tramite

    filas = db.scalars(select(Tramite).where(
        Tramite.consultorio_id == usuario.consultorio_id, Tramite.paciente_id == paciente_id
    ).order_by(Tramite.estado_desde.desc()))  # fmt: skip
    return [
        {
            "id": str(t.id),
            "estado": t.estado,
            "modalidad": t.modalidad,
            "aseguradora": t.aseguradora,
            "folio": t.folio,
            "version": t.version,
        }
        for t in filas
    ]


@router.post("/tramites/plazos/revisar", dependencies=[Depends(requiere("tramite", "editar"))])
def revisar_plazos(db: BaseDatos, usuario: UsuarioActual):
    """E8: lo llama el temporizador (o la asistente al abrir la lista); repetirlo no duplica."""
    creados = tramites.revisar_plazos(db, usuario)
    db.commit()
    return JSONResponse({"pendientes_creados": creados})


@router.get("/tramites/{tramite_id}", dependencies=[Depends(requiere("tramite", "leer"))])
def leer(tramite_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    try:
        t = tramites._propio(db, usuario, tramite_id)
    except tramites.NoEncontrado:
        return _json(404, "no encontrado")
    return JSONResponse(_leer(db, usuario, t))


@router.post(
    "/tramites/{tramite_id}/transiciones", dependencies=[Depends(requiere("tramite", "editar"))]
)
def transicionar(
    tramite_id: uuid.UUID, datos: TransicionEntrada, db: BaseDatos, usuario: UsuarioActual
):
    datos_servicio = datos.model_dump(exclude={"a", "nota"})
    if datos.coaseguro is not None:
        datos_servicio["coaseguro"] = datos.coaseguro.model_dump()
    if datos.checklist is not None:
        datos_servicio["checklist"] = datos.checklist.model_dump(exclude_none=True)
    try:
        t = tramites.transicionar(db, usuario, tramite_id, datos.a, datos.nota, datos_servicio)
    except tramites.NoEncontrado:
        db.rollback()
        return _json(404, "no encontrado")
    except tramites.TransicionInvalida:
        db.rollback()
        return _json(409, "transición no permitida desde el estado actual")
    except tramites.Conflicto:
        db.rollback()
        return _json(409, "el trámite cambió; vuelve a cargarlo")
    except tramites.Condicion as error:
        db.rollback()
        return _json(422, "falta una condición de la transición", faltan=error.faltan)
    respuesta = _leer(db, usuario, t)
    db.commit()
    return JSONResponse(respuesta)


@router.get("/tramites/{tramite_id}/checklist", dependencies=[Depends(requiere("tramite", "leer"))])
def checklist(tramite_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    try:
        t = tramites._propio(db, usuario, tramite_id)
    except tramites.NoEncontrado:
        return _json(404, "no encontrado")
    return JSONResponse(
        {"modalidad": t.modalidad, "faltan": tramites.faltantes_checklist(db, usuario, t)}
    )


@router.get(
    "/tramites/{tramite_id}/informe.pdf", dependencies=[Depends(requiere("tramite", "leer"))]
)
def informe(tramite_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    try:
        contenido = tramites.informe_pdf(db, usuario, tramite_id)
    except tramites.NoEncontrado:
        return _json(404, "no encontrado")
    except pdf.PdfFallido:
        return _json(503, "no se pudo generar el PDF")
    db.commit()
    return Response(
        contenido,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="informe-{tramite_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox",
        },
    )

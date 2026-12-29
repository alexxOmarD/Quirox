"""Facturas CFDI: subir el XML (y el PDF) y cotejarlo contra el cargo (QRX-029, IDEA.md §5-§6).

El cotejo se calcula al leer, contra el total del cargo tal como lo entrega `GET /api/cargos/{id}`.
El XML es entrada no confiable: el servicio lo lee sin DTD ni entidades y con tope de tamaño.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.exc import IntegrityError

from app.deps import BaseDatos, del_consultorio, requiere
from app.models.cobros import Factura
from app.schemas.base import Id, Salida
from app.services import almacenamiento, auth, facturas

router = APIRouter(prefix="/api", tags=["facturas"])


def almacen_actual() -> almacenamiento.Almacenamiento:
    return almacenamiento.almacen_por_omision()


def escaner_actual() -> almacenamiento.EscanerDeArchivos:
    return almacenamiento.escaner_por_omision()


Almacen = Annotated[almacenamiento.Almacenamiento, Depends(almacen_actual)]
Escaner = Annotated[almacenamiento.EscanerDeArchivos, Depends(escaner_actual)]


class FacturaResumen(Salida):
    uuid_fiscal: Id
    total_centavos: int
    cargo_id: Id | None
    creada_en: datetime


class FacturaDetalle(FacturaResumen):
    paciente_id: Id
    forma_pago: str | None
    rfc_receptor: str
    xml_archivo_id: Id
    pdf_archivo_id: Id | None
    # Total del cargo con la misma suma que GET /api/cargos/{id}; None si no hay cargo.
    cargo_total_centavos: int | None
    # Lista vacía = coincide. "total" compara con el cargo; "rfc_receptor" con el perfil fiscal.
    diferencias: list[dict]
    # Solo en el alta: el uso CFDI no tiene columna (sin migración en este alcance).
    uso_cfdi: str | None = None


async def _leer(archivo: UploadFile, maximo: int) -> bytes:
    """Corta la lectura al pasar el límite: nunca se lee de más."""
    partes: list[bytes] = []
    total = 0
    while trozo := await archivo.read(1024 * 1024):
        total += len(trozo)
        if total > maximo:
            raise HTTPException(413, "el archivo es demasiado grande")
        partes.append(trozo)
    return b"".join(partes)


def _detalle(vista: facturas.Vista, uso_cfdi: str | None = None) -> FacturaDetalle:
    factura = vista.factura
    return FacturaDetalle(
        id=factura.id,
        uuid_fiscal=factura.uuid_fiscal,
        total_centavos=factura.total_centavos,
        cargo_id=factura.cargo_id,
        creada_en=factura.creada_en,
        paciente_id=factura.paciente_id,
        forma_pago=factura.forma_pago or None,
        rfc_receptor=factura.rfc_receptor,
        xml_archivo_id=factura.xml_archivo_id,
        pdf_archivo_id=factura.pdf_archivo_id,
        cargo_total_centavos=vista.cargo_total_centavos,
        diferencias=vista.diferencias,
        uso_cfdi=uso_cfdi,
    )


@router.post("/facturas", status_code=201, response_model=FacturaDetalle)
async def subir(
    db: BaseDatos,
    almacen: Almacen,
    escaner: Escaner,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("factura", "crear"))],
    paciente_id: Annotated[uuid.UUID, Form()],
    xml: Annotated[UploadFile, File()],
    cargo_id: Annotated[uuid.UUID | None, Form()] = None,
    pdf: Annotated[UploadFile | None, File()] = None,
) -> FacturaDetalle:
    datos_xml = await _leer(xml, facturas.MAXIMO_XML_BYTES)
    datos_pdf = await _leer(pdf, almacenamiento.MAXIMO_BYTES) if pdf is not None else None
    try:
        alta = facturas.registrar(
            db, quien, paciente_id, cargo_id, datos_xml, datos_pdf, almacen, escaner
        )
    except facturas.Rechazo as rechazo:
        db.rollback()
        raise HTTPException(rechazo.estado, rechazo.detalle) from None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        facturas.borrar_archivos(almacen, alta.claves)
        raise HTTPException(409, "esta factura ya está registrada") from None
    except Exception:
        db.rollback()
        facturas.borrar_archivos(almacen, alta.claves)
        raise
    return _detalle(facturas.ver(db, quien, alta.factura), alta.uso_cfdi)


@router.get("/facturas", response_model=list[FacturaResumen])
def listar(
    paciente_id: uuid.UUID,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("factura", "leer"))],
) -> list[Factura]:
    return facturas.listar(db, quien, paciente_id)


@router.get("/facturas/{factura_id}", response_model=FacturaDetalle)
def leer(
    factura_id: uuid.UUID,
    db: BaseDatos,
    quien: Annotated[auth.UsuarioSesion, Depends(requiere("factura", "leer"))],
) -> FacturaDetalle:
    factura = del_consultorio(db, Factura, factura_id, quien.consultorio_id)
    return _detalle(facturas.ver(db, quien, factura))

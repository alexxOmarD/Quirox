"""Historial clínico en PDF del paciente (QRX-024, spec 002 N16)."""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response

from app.deps import BaseDatos, UsuarioActual, requiere
from app.services import historial, libro, pdf

router = APIRouter(prefix="/api", tags=["historial"])


@router.get(
    "/pacientes/{paciente_id}/historial.pdf",
    dependencies=[Depends(requiere("consulta", "leer")), Depends(requiere("receta", "leer"))],
)
def descargar(paciente_id: uuid.UUID, db: BaseDatos, usuario: UsuarioActual):
    try:
        contenido = historial.pdf_de(db, usuario, paciente_id)
    except libro.NoEncontrado:
        return JSONResponse({"detail": "no encontrado"}, 404)
    except pdf.PdfFallido:
        return JSONResponse({"detail": "no se pudo generar el PDF"}, 503)
    db.commit()
    return Response(
        contenido,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="historial-{str(paciente_id)[:8]}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox",
        },
    )

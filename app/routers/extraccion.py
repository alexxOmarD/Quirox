"""Extracción de la constancia y la póliza (QRX-020). STUB de la prueba roja."""

from fastapi import APIRouter

from app.services.extraccion import LectorFake

router = APIRouter(prefix="/api", tags=["extraccion"])


def lector_actual() -> LectorFake:
    return LectorFake()


@router.post("/documentos/{documento_id}/extraer", status_code=201)
def extraer(documento_id: str) -> dict:
    return {"solicitud_ia_id": None, "propuesta": {"rfc": None, "cp": None}}


@router.post("/extracciones/{solicitud_id}/resolver")
def resolver(solicitud_id: str) -> dict:
    return {}

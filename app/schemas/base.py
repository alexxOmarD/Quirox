"""Reglas comunes del contrato de la API."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

Id = uuid.UUID
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
# Dinero: entero en centavos. `StrictInt` rechaza 800.5, "80000" y 80000.0.
Centavos = Annotated[StrictInt, Field(ge=0, le=10**12)]
CentavosPositivos = Annotated[StrictInt, Field(gt=0, le=10**12)]
Rol = Literal["medico", "asistente"]
Pagador = Literal["paciente", "aseguradora"]
FormaPago = Literal["efectivo", "tarjeta", "transferencia", "cheque"]


class Entrada(BaseModel):
    """Cuerpo de una petición: rechaza campos extra (nunca llega `consultorio_id`)."""

    model_config = ConfigDict(extra="forbid")


class Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Id

"""`uv run python -m app.fixtures`: carga el caso de referencia ficticio."""

from app.db import get_engine
from app.fixtures.semilla import cargar

for nombre, id_ in cargar(get_engine()).items():
    print(f"{nombre}: {id_}")

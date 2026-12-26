"""`uv run python -m app.fixtures`: carga el caso de referencia ficticio con la cuenta dueña."""

from app.fixtures import semilla
from app.operador import motor_dueno

for nombre, id_ in semilla.cargar(motor_dueno()).items():
    print(f"{nombre}: {id_}")

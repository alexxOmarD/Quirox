"""`uv run python -m app.fixtures`: carga el caso de referencia ficticio con la cuenta dueña.

Antes de escribir muestra a qué base se conectó y pide confirmar su nombre.
"""

import sys

from app.fixtures import semilla
from app.operador import Argumentos, ErrorOperador, ejecutar, motor_dueno, preguntar


def sembrar(confirmada: str | None) -> str:
    motor = motor_dueno()
    try:
        with motor.connect() as conexion:
            # Lo que dice la conexión, no la URL: también cuentan `PGHOST` y otras variables.
            destino = conexion.connection.driver_connection.info
            base = destino.dbname
            print(f"Servidor: {destino.host}:{destino.port}\nBase: {base}")
        if confirmada is None:
            if not sys.stdin.isatty():
                raise ErrorOperador("sin terminal hay que confirmar la base con --base NOMBRE")
            confirmada = preguntar("Escribe el nombre de la base para cargar datos ficticios: ")
        if confirmada.strip() != base:
            raise ErrorOperador("el nombre no coincide con el de la base")
        ids = semilla.cargar(motor)
    finally:
        motor.dispose()
    return "\n".join(f"{nombre}: {id_}" for nombre, id_ in ids.items())


def main() -> int:
    parser = Argumentos(prog="python -m app.fixtures", description=__doc__)
    parser.add_argument("--base", metavar="NOMBRE", help="confirma la base sin preguntar")
    argumentos = parser.parse_args()
    return ejecutar(lambda: sembrar(argumentos.base))


if __name__ == "__main__":
    sys.exit(main())

import os

import pytest
from sqlalchemy import create_engine, make_url
from sqlalchemy.exc import OperationalError

# Los tests usan su propia base, nunca la de desarrollo. CI define DATABASE_URL.
_CANDIDATES = (
    "postgresql+psycopg://quirox:quirox@localhost:5432/quirox_test",  # docker compose
    "postgresql+psycopg:///quirox_test",  # PostgreSQL local, usuario del sistema
)


def _first_reachable() -> str:
    for url in _CANDIDATES:
        engine = create_engine(url, connect_args={"connect_timeout": 1})
        try:
            with engine.connect():
                return url
        except OperationalError:
            continue
        finally:
            engine.dispose()
    return _CANDIDATES[0]


if not os.environ.get("DATABASE_URL"):
    os.environ["DATABASE_URL"] = _first_reachable()

# Los tests crean y borran tablas: nunca contra una base que no sea de pruebas.
if not (make_url(os.environ["DATABASE_URL"]).database or "").endswith("_test"):
    pytest.exit("DATABASE_URL debe apuntar a una base cuyo nombre termine en _test", returncode=4)

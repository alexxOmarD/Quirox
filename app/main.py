import importlib
import logging
import pkgutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from app import models, routers  # noqa: F401  (importar `models` registra todas las tablas)
from app.config import settings
from app.db import get_engine

logger = logging.getLogger("quirox")

app = FastAPI(
    title="Quirox",
    docs_url="/api/docs" if settings.api_docs else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.api_docs else None,
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}
# `/api/docs` carga sus archivos de un CDN, por eso queda fuera de la política.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


@app.middleware("http")
async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    path = request.url.path
    if path != "/api/docs":
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    if path.startswith("/api/"):
        # Datos de salud: ni el navegador ni un intermediario guardan respuestas.
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/ready")
def ready(engine: Annotated[Engine, Depends(get_engine)]) -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("select 1"))
    except SQLAlchemyError as error:
        # Solo el tipo: el mensaje del driver puede traer datos de la conexión.
        logger.warning("base de datos no disponible: %s", type(error).__name__)
        raise HTTPException(503, "base de datos no disponible") from None
    return {"status": "ok"}


# Cada `app/routers/<f>.py` que exponga `router` queda montado: este archivo no se vuelve a editar.
# Se usa `routers` (no `app.routers`) porque la variable `app` tapa al paquete del mismo nombre.
for module in pkgutil.iter_modules(routers.__path__):
    router = getattr(importlib.import_module(f"{routers.__name__}.{module.name}"), "router", None)
    if router is not None:
        app.include_router(router)


class SinglePageApp(StaticFiles):
    """Sirve el build; las rutas del frontend (`/agenda`) devuelven `index.html`."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            is_page = not path.startswith(("api/", "assets/")) and path != "api"
            if error.status_code == 404 and is_page:
                return await super().get_response("index.html", scope)
            raise


# Se monta al final: /api/* siempre gana sobre los archivos estáticos.
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
if WEB_DIST.is_dir():
    app.mount("/", SinglePageApp(directory=WEB_DIST, html=True), name="web")

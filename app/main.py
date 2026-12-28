import importlib
import logging
import pkgutil
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from app import models, routers  # noqa: F401  (importar `models` registra todas las tablas)
from app.config import settings
from app.db import get_engine, rol_evade_rls
from app.deps import origen_valido
from app.services.almacenamiento import LimiteDeCuerpo

# uvicorn solo configura sus propios logs: sin esto se pierden los eventos de acceso.
logging.basicConfig(level=logging.INFO)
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


# Escrituras sin cookie que pueden venir de fuera (plan 001 §Design); llevan sus propios límites.
SIN_ORIGEN_PROPIO = re.compile(r"/api/solicitudes|/api/ligas/[^/]+/documentos")


# El token de una liga y la firma de una URL son credenciales: no deben quedar en el log de acceso
# de uvicorn (spec 001 L6). Se enmascaran en la ruta antes de que se escriba la línea.
_SECRETOS_EN_RUTA = re.compile(r"(/api/ligas/)[^/\s?\"]+|(firma=)[^&\s\"]+")


def redactar_acceso(registro: logging.LogRecord) -> bool:
    if isinstance(registro.args, tuple):
        registro.args = tuple(
            _SECRETOS_EN_RUTA.sub(lambda m: f"{m.group(1) or m.group(2)}***", a)
            if isinstance(a, str)
            else a
            for a in registro.args
        )
    return True


logging.getLogger("uvicorn.access").addFilter(redactar_acceso)
app.add_middleware(LimiteDeCuerpo)


@app.middleware("http")
async def exigir_origen(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """CSRF (S5): toda escritura en la API trae el `Origin` de la aplicación."""
    path = request.url.path
    escribe = request.method not in ("GET", "HEAD", "OPTIONS") and path.startswith("/api/")
    exento = request.method == "POST" and SIN_ORIGEN_PROPIO.fullmatch(path)
    if escribe and not exento and not origen_valido(request.headers.get("origin")):
        return JSONResponse({"detail": "origen no permitido"}, 403)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def entrada_invalida(_: Request, error: RequestValidationError) -> JSONResponse:
    """Dice qué campo falló sin repetir lo enviado, que puede ser una contraseña."""

    def limpio(parte: str | int) -> str | int:
        # Un campo de más trae el nombre que escribió el cliente.
        return parte if isinstance(parte, int) or parte.isidentifier() else "?"

    detalle = [
        {"loc": [limpio(x) for x in e["loc"]], "msg": e["msg"], "type": e["type"]}
        for e in error.errors()
    ]
    return JSONResponse({"detail": detalle}, 422)


# Va después de `exigir_origen` para envolverlo: sus rechazos también llevan las cabeceras.
@app.middleware("http")
async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    path = request.url.path
    if path != "/api/docs":
        # Una respuesta puede traer una política más estricta (la descarga de archivos: `sandbox`).
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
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
            evade_rls = rol_evade_rls(connection)
    except SQLAlchemyError as error:
        # Solo el tipo: el mensaje del driver puede traer datos de la conexión.
        logger.warning("base de datos no disponible: %s", type(error).__name__)
        raise HTTPException(503, "base de datos no disponible") from None
    if evade_rls:
        logger.error("la cuenta de la base evade RLS (ADR 0003): revisa APP_DATABASE_URL")
        raise HTTPException(503, "configuración insegura de la base de datos")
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

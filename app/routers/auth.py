"""Login, sesión y contraseña propia (spec 001)."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import Field, StringConstraints, model_validator

from app.config import settings
from app.deps import COOKIE, BaseDatos, SesionActual, UsuarioActual, ip_cliente, requiere
from app.schemas.base import Entrada, Rol, Salida
from app.schemas.base import Id as Identificador
from app.services import auth, dos_pasos

router = APIRouter(prefix="/api/auth", tags=["acceso"])
dormir = asyncio.sleep  # las pruebas la reemplazan

Correo = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s\x00@]+@[^\s\x00@]+$"),
]
# El tope evita gastar CPU con contraseñas enormes.
Contrasena = Annotated[str, Field(min_length=1, max_length=1024)]

MENSAJES = {
    401: "correo o contraseña incorrectos",
    403: "la contraseña actual no es correcta",
    429: "demasiados intentos; espera antes de volver a probar",
}


class LoginEntrada(Entrada):
    """Primer paso: correo y contraseña. Segundo paso: el boleto que se recibió y el código."""

    correo: Correo | None = None
    contrasena: Contrasena | None = None
    boleto: Annotated[str, StringConstraints(min_length=1, max_length=128)] | None = None
    codigo: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)] | None
    ) = None

    @model_validator(mode="after")
    def un_paso_completo(self) -> "LoginEntrada":
        primero = self.correo is not None and self.contrasena is not None
        segundo = self.boleto is not None and self.codigo is not None
        campos = [self.correo, self.contrasena, self.boleto, self.codigo]
        if primero == segundo or sum(c is not None for c in campos) != 2:
            raise ValueError("manda correo y contraseña, o el boleto y el código")
        return self


class CambioContrasena(Entrada):
    actual: Contrasena
    nueva: Contrasena


class UsuarioSesionLeer(Salida):
    nombre: str
    rol: Rol
    consultorio_id: Identificador


class YoLeer(UsuarioSesionLeer):
    # El médico que aún no lo activa solo puede hacer eso (spec 001, T1); la web lo lleva directo.
    falta_segundo_paso: bool


class LoginSalida(Entrada):
    """Con segundo paso activo no hay `usuario` ni cookie: solo el `boleto` para completarlo."""

    usuario: UsuarioSesionLeer | None = None
    boleto: str | None = None


def rechazar(resultado: auth.Resultado) -> None:
    if resultado.error is None:
        return
    cabeceras = {"Retry-After": str(resultado.reintentar_en)} if resultado.error == 429 else None
    mensaje = MENSAJES.get(
        resultado.error, f"la contraseña necesita al menos {settings.contrasena_minima} caracteres"
    )
    raise HTTPException(resultado.error, mensaje, headers=cabeceras)


@router.post("/login")
async def login(
    datos: LoginEntrada, request: Request, response: Response, db: BaseDatos
) -> LoginSalida:
    if datos.boleto is not None and datos.codigo is not None:
        segundo = await run_in_threadpool(
            dos_pasos.completar_login, db, datos.boleto, datos.codigo, ip_cliente(request)
        )
        rechazar(segundo)
        return entregar_sesion(response, segundo)
    resultado = await run_in_threadpool(
        auth.iniciar_sesion, db, datos.correo, datos.contrasena, ip_cliente(request)
    )
    if resultado.demora:
        # Sin ocupar un hilo ni una conexión: la transacción ya terminó.
        await dormir(resultado.demora)
    rechazar(resultado)
    if resultado.boleto:
        return LoginSalida(boleto=resultado.boleto)
    return entregar_sesion(response, resultado)


def entregar_sesion(response: Response, resultado: auth.Resultado) -> LoginSalida:
    response.set_cookie(
        COOKIE,
        resultado.token,
        max_age=settings.sesion_vida_dias * 24 * 3600,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return LoginSalida(usuario=UsuarioSesionLeer.model_validate(resultado.usuario))


@router.post(
    "/logout", status_code=204, dependencies=[Depends(requiere("perfil_propio", "editar"))]
)
def logout(sesion: SesionActual, response: Response, db: BaseDatos) -> None:
    auth.cerrar_sesion(db, sesion)
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")


@router.get("/yo", dependencies=[Depends(requiere("perfil_propio", "leer"))])
def yo(usuario: UsuarioActual, db: BaseDatos) -> YoLeer:
    falta = (
        settings.exigir_dos_pasos
        and usuario.rol == "medico"
        and not dos_pasos.tiene_segundo_paso(db, usuario.id)
    )
    return YoLeer(
        id=usuario.id, nombre=usuario.nombre, rol=usuario.rol,
        consultorio_id=usuario.consultorio_id, falta_segundo_paso=falta,
    )  # fmt: skip


@router.post(
    "/contrasena", status_code=204, dependencies=[Depends(requiere("perfil_propio", "editar"))]
)
def contrasena(
    datos: CambioContrasena, request: Request, sesion: SesionActual, db: BaseDatos
) -> None:
    rechazar(auth.cambiar_contrasena(db, sesion, datos.actual, datos.nueva, ip_cliente(request)))

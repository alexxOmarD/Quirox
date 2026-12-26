"""Acceso (QRX-009, spec 001): login, límites, sesión, origen y permisos."""

import re
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi import APIRouter, Depends, FastAPI
from fastapi.routing import RouteContext, iter_route_contexts
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import DBAPIError

from app import deps
from app.config import settings
from app.db import get_engine
from app.main import app
from app.routers import auth as rutas
from app.services import auth, permisos

RAIZ = Path(__file__).resolve().parents[2]
ORIGEN = "https://quirox.test"
COOKIE = "__Host-quirox_sesion"
CLAVE = "contrasena-ficticia-1"
HASH = PasswordHasher().hash(CLAVE)
ROL_PRUEBA = "quirox_prueba_app"


# --- Piezas comunes (también las usan test_aislamiento y test_health) ---------------------------


@pytest.fixture(scope="module")
def admin():
    """Dueño de la base: prepara datos. La aplicación nunca usa esta conexión."""
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "migrations"))
    command.upgrade(config, "head")
    motor = create_engine(settings.database_url)
    yield motor
    motor.dispose()


@pytest.fixture(scope="module")
def motor_app(admin):
    """Conexión real con una cuenta que solo es miembro de `quirox_app`, como en producción."""
    clave = secrets.token_hex(16)
    with admin.begin() as c:
        c.execute(text(f"DROP ROLE IF EXISTS {ROL_PRUEBA}"))
        c.execute(text(f"CREATE ROLE {ROL_PRUEBA} LOGIN PASSWORD '{clave}' IN ROLE quirox_app"))
    url = make_url(settings.database_url).set(username=ROL_PRUEBA, password=clave)
    motor = create_engine(url)
    yield motor
    motor.dispose()
    with admin.begin() as c:
        c.execute(text(f"DROP ROLE IF EXISTS {ROL_PRUEBA}"))


def insertar(conexion, tabla: str, **valores) -> uuid.UUID:
    valores.setdefault("id", uuid.uuid4())
    columnas, marcas = ", ".join(valores), ", ".join(f":{c}" for c in valores)
    conexion.execute(text(f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas})"), valores)
    return valores["id"]


def crear_consultorio(admin) -> dict:
    """Consultorio ficticio con médico, asistente y un paciente."""
    with admin.begin() as c:
        cid = insertar(c, "consultorios", nombre="Ficticio", slug=uuid.uuid4().hex)
        datos = {"consultorio": cid}
        for rol in ("medico", "asistente"):
            datos[f"correo_{rol}"] = f"{rol}-{uuid.uuid4().hex}@ejemplo.test"
            datos[rol] = insertar(
                c, "usuarios", consultorio_id=cid, correo=datos[f"correo_{rol}"],
                nombre="Persona Ficticia", contrasena_hash=HASH, rol=rol,
            )  # fmt: skip
        datos["paciente"] = insertar(c, "pacientes", consultorio_id=cid, nombre="Paciente Ficticia")
    return datos


def ip_nueva() -> str:
    """Los intentos quedan en la base: una IP fija chocaría con el límite al repetir la prueba."""
    return f"10.{secrets.randbelow(256)}.{secrets.randbelow(256)}.{secrets.randbelow(256)}"


def cliente_de(aplicacion, ip: str | None = None) -> TestClient:
    """Cada cliente llega desde su propia IP, para que los límites no se mezclen entre pruebas."""
    ip = ip or ip_nueva()
    return TestClient(aplicacion, base_url=ORIGEN, headers={"Origin": ORIGEN}, client=(ip, 5000))


def entrar(cliente: TestClient, correo: str, contrasena: str = CLAVE):
    return cliente.post("/api/auth/login", json={"correo": correo, "contrasena": contrasena})


@pytest.fixture
def app_real(motor_app, monkeypatch):
    monkeypatch.setattr(settings, "origen_app", ORIGEN)
    app.dependency_overrides[get_engine] = lambda: motor_app
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
def cliente(app_real):
    return cliente_de(app_real)


@pytest.fixture
def datos(admin):
    return crear_consultorio(admin)


@pytest.fixture
def esperas(monkeypatch):
    """Reemplaza la espera real y anota cuánto se habría esperado."""
    anotadas: list[float] = []

    async def dormir(segundos: float) -> None:
        anotadas.append(segundos)

    monkeypatch.setattr(rutas, "dormir", dormir)
    return anotadas


def uno(admin, sql: str, **valores):
    with admin.connect() as c:
        return c.execute(text(sql), valores).scalar_one()


def cambiar(admin, sql: str, **valores) -> None:
    with admin.begin() as c:
        c.execute(text(sql), valores)


def sesiones_de(admin, usuario) -> int:
    return uno(admin, "SELECT count(*) FROM sesiones WHERE usuario_id = :u", u=usuario)


# --- Login --------------------------------------------------------------------------------------


def test_login_correcto_crea_sesion(admin, cliente, datos):
    respuesta = entrar(cliente, datos["correo_medico"].upper())

    assert respuesta.status_code == 200
    assert respuesta.json()["usuario"] == {
        "id": str(datos["medico"]),
        "nombre": "Persona Ficticia",
        "rol": "medico",
        "consultorio_id": str(datos["consultorio"]),
    }
    cabecera = respuesta.headers["set-cookie"]
    assert cabecera.startswith(f"{COOKIE}=")
    atributos = {a.strip().lower() for a in cabecera.split(";")[1:]}
    assert {"httponly", "secure", "samesite=lax", "path=/"} <= atributos
    assert not [a for a in atributos if a.startswith("domain")]
    token = cliente.cookies[COOKIE]
    assert token not in respuesta.text
    # En la base solo queda el hash del token.
    guardado = uno(
        admin, "SELECT token_hash FROM sesiones WHERE usuario_id = :u", u=datos["medico"]
    )
    assert guardado != token and guardado == auth.hash_token(token)
    assert cliente.get("/api/auth/yo").json()["id"] == str(datos["medico"])


def test_login_con_contrasena_incorrecta_no_crea_sesion(admin, cliente, datos):
    respuesta = entrar(cliente, datos["correo_medico"], "otra-contrasena-1")

    assert respuesta.status_code == 401
    assert "set-cookie" not in respuesta.headers
    assert sesiones_de(admin, datos["medico"]) == 0


def test_login_no_revela_si_el_correo_existe(admin, cliente, datos, monkeypatch):
    cambiar(admin, "UPDATE usuarios SET activo = false WHERE id = :u", u=datos["asistente"])
    verificaciones = []
    real = auth.verificar_hash

    def contar(guardado, contrasena):
        verificaciones.append(guardado)
        return real(guardado, contrasena)

    monkeypatch.setattr(auth, "verificar_hash", contar)
    respuestas = [
        entrar(cliente, datos["correo_medico"], "otra-contrasena-1"),
        entrar(cliente, f"{uuid.uuid4().hex}@ejemplo.test"),
        entrar(cliente, datos["correo_asistente"]),  # contraseña correcta, usuario desactivado
    ]

    assert [r.status_code for r in respuestas] == [401, 401, 401]
    assert len({r.text for r in respuestas}) == 1
    # Mismo trabajo: una verificación argon2 con los mismos parámetros en cada caso.
    assert len(verificaciones) == 3
    assert len({v.rsplit("$", 2)[0] for v in verificaciones}) == 1


def test_demasiados_intentos_bloquean_temporalmente(admin, cliente, datos):
    correo = datos["correo_medico"]
    assert [entrar(cliente, correo, "mala-contrasena").status_code for _ in range(5)] == [401] * 5

    bloqueado = entrar(cliente, correo)  # correcta, y aun así bloqueada
    assert bloqueado.status_code == 429
    assert 0 < int(bloqueado.headers["retry-after"]) <= 15 * 60
    assert sesiones_de(admin, datos["medico"]) == 0
    # Insistir durante el bloqueo no lo alarga: no se anotan más fallos.
    fallos = "SELECT count(*) FROM intentos_login WHERE correo_hash = :h"
    assert uno(admin, fallos, h=auth.hash_correo(correo)) == 5

    cambiar(
        admin,
        "UPDATE intentos_login SET creado_en = creado_en - interval '16 minutes' "
        "WHERE correo_hash = :h",
        h=auth.hash_correo(correo),
    )
    assert entrar(cliente, correo).status_code == 200


def test_intentos_simultaneos_no_se_saltan_el_bloqueo(app_real, datos):
    """Diez a la vez cuentan igual que diez seguidos: cinco se evalúan y el resto se bloquea."""
    ip = ip_nueva()
    probar = lambda _: (
        entrar(cliente_de(app_real, ip), datos["correo_medico"], "mala-contrasena").status_code
    )
    with ThreadPoolExecutor(10) as grupo:
        codigos = sorted(grupo.map(probar, range(10)))
    assert codigos == [401] * 5 + [429] * 5


def test_limite_por_ip_frena_el_rociado_de_contrasenas(app_real, datos, monkeypatch):
    cliente = cliente_de(app_real)
    monkeypatch.setattr(settings, "login_techo_ip", 6)
    correos = [f"{uuid.uuid4().hex}@ejemplo.test" for _ in range(6)]
    # Un encabezado inventado por el cliente no cambia la IP que se cuenta.
    codigos = [
        cliente.post(
            "/api/auth/login",
            json={"correo": c, "contrasena": "Primavera2027"},
            headers={"X-Forwarded-For": f"203.0.113.{i}"},
        ).status_code
        for i, c in enumerate(correos)
    ]
    assert codigos == [401] * 6

    monkeypatch.setattr(auth, "verificar_hash", lambda *_: pytest.fail("calculó el hash"))
    frenado = entrar(cliente, datos["correo_medico"])
    assert frenado.status_code == 429
    assert int(frenado.headers["retry-after"]) > 0


def test_la_ip_sale_solo_del_salto_del_proxy_de_confianza():
    cadena = "198.51.100.9, 203.0.113.7"
    assert auth.ip_del_cliente("10.0.0.1", cadena, saltos=0) == "10.0.0.1"
    assert auth.ip_del_cliente("10.0.0.1", cadena, saltos=1) == "203.0.113.7"
    assert auth.ip_del_cliente("10.0.0.1", "no-es-ip", saltos=1) == "10.0.0.1"
    # Quien tiene un /64 de IPv6 no obtiene un cupo por dirección.
    assert auth.ip_del_cliente("2001:db8::1", None, saltos=0) == auth.ip_del_cliente(
        "2001:db8::ffff", None, saltos=0
    )


def test_techo_por_cuenta_demora_sin_bloquear(admin, cliente, datos, esperas):
    correo = datos["correo_medico"]
    assert entrar(cliente, correo).status_code == 200
    assert esperas == []
    with admin.begin() as c:
        for i in range(20):
            insertar(
                c, "intentos_login", correo_hash=auth.hash_correo(correo), ip=f"192.0.2.{i}",
                creado_en=datetime.now(UTC) - timedelta(minutes=30),
            )  # fmt: skip

    assert entrar(cliente, correo).status_code == 200
    assert esperas == [5]
    assert entrar(cliente, correo, "mala-contrasena").status_code == 401
    assert esperas == [5, 5]


def test_contrasena_se_guarda_como_hash(admin, cliente, datos):
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    nueva = "otra-contrasena-ficticia"
    cuerpo = {"actual": CLAVE, "nueva": nueva}
    assert cliente.post("/api/auth/contrasena", json=cuerpo).status_code == 204

    guardado = uno(admin, "SELECT contrasena_hash FROM usuarios WHERE id = :u", u=datos["medico"])
    assert guardado.startswith("$argon2id$")
    assert nueva not in guardado


def test_bloqueo_de_una_ip_no_bloquea_otra(app_real, datos):
    una, otra = cliente_de(app_real), cliente_de(app_real)
    for _ in range(5):
        entrar(una, datos["correo_medico"], "mala-contrasena")

    assert entrar(una, datos["correo_medico"]).status_code == 429
    assert entrar(otra, datos["correo_medico"]).status_code == 200


def test_contrasena_corta_se_rechaza(admin, cliente, datos):
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    respuesta = cliente.post("/api/auth/contrasena", json={"actual": CLAVE, "nueva": "corta-11chr"})

    assert respuesta.status_code == 422
    assert "corta-11chr" not in respuesta.text
    guardado = uno(admin, "SELECT contrasena_hash FROM usuarios WHERE id = :u", u=datos["medico"])
    assert guardado == HASH


def test_error_de_la_base_no_escribe_el_correo(admin):
    motor = get_engine.__wrapped__()
    try:
        with motor.connect() as c, pytest.raises(DBAPIError) as error:
            c.execute(text("SELECT * FROM no_existe WHERE correo = :c"), {"c": "ana@ejemplo.test"})
    finally:
        motor.dispose()
    assert "no_existe" in str(error.value)
    assert "ana@ejemplo.test" not in str(error.value)


@pytest.mark.parametrize(
    "cuerpo",
    [
        r'{"correo": "a@b.test", "contrasena": "\ud800secreto-ficticio"}',
        r'{"correo": "a@b.test", "contrasena": "x", "\ud800secreto-ficticio": 1}',
        '{"correo": "a@b.test", "contrasena": "' + "secreto-ficticio" * 100 + '"}',
        '{"correo": "secreto-ficticio", "contrasena": "x"}',
    ],
)
def test_entrada_invalida_responde_422_sin_repetir_lo_enviado(app_real, cuerpo):
    cliente = TestClient(
        app_real, base_url=ORIGEN, headers={"Origin": ORIGEN}, raise_server_exceptions=False
    )
    respuesta = cliente.post(
        "/api/auth/login", content=cuerpo, headers={"Content-Type": "application/json"}
    )
    assert respuesta.status_code == 422
    assert "secreto-ficticio" not in respuesta.text
    assert respuesta.json()["detail"][0]["loc"][0] == "body"


def test_los_intentos_viejos_se_borran_al_entrar(admin, motor_app, cliente, datos):
    marca = uuid.uuid4().hex
    with admin.begin() as c:
        for dias in (1, 8):
            insertar(
                c, "intentos_login", correo_hash=f"{marca}-{dias}", ip="192.0.2.1",
                creado_en=datetime.now(UTC) - timedelta(days=dias),
            )  # fmt: skip
    assert entrar(cliente, datos["correo_medico"]).status_code == 200

    with admin.connect() as c:
        quedan = c.scalars(
            text("SELECT correo_hash FROM intentos_login WHERE correo_hash LIKE :m"),
            {"m": f"{marca}-%"},
        ).all()
        borra = c.scalar(
            text("SELECT has_table_privilege('quirox_app', 'intentos_login', 'DELETE')")
        )
    assert quedan == [f"{marca}-1"]
    assert not borra  # la aplicación no puede borrar los recientes para saltarse el límite


# --- Sesión -------------------------------------------------------------------------------------


def rutas_de_la_api() -> list[tuple[str, RouteContext]]:
    encontradas = [
        (metodo, r)
        for r in iter_route_contexts(app.routes)
        if (r.path or "").startswith("/api/")
        for metodo in r.methods or ()
    ]
    assert {r.path for _, r in encontradas} >= {"/api/health", "/api/auth/yo"}
    return encontradas


def test_sin_sesion_responde_401(cliente):
    privadas = [(m, r.path) for m, r in rutas_de_la_api() if (m, r.path) not in permisos.PUBLICOS]
    assert privadas
    for metodo, ruta in privadas:
        ruta = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), ruta)
        assert cliente.request(metodo, ruta).status_code == 401, f"{metodo} {ruta}"
    cliente.cookies.set(COOKIE, "token-inventado")
    assert cliente.get("/api/auth/yo").status_code == 401


def test_logout_invalida_la_sesion(cliente, datos):
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    token = cliente.cookies[COOKIE]
    assert cliente.post("/api/auth/logout").status_code == 204
    assert COOKIE not in cliente.cookies

    cliente.cookies.set(COOKIE, token)
    assert cliente.get("/api/auth/yo").status_code == 401


@pytest.mark.parametrize(
    "cambio",
    [
        "usada_en = now() - interval '12 hours 1 minute'",
        "expira_en = now() - interval '1 second'",
    ],
)
def test_sesion_expirada_se_rechaza(admin, cliente, datos, cambio):
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    vida = uno(
        admin, "SELECT expira_en - creada_en FROM sesiones WHERE usuario_id = :u", u=datos["medico"]
    )
    assert abs(vida - timedelta(days=7)) < timedelta(minutes=1)
    assert cliente.get("/api/auth/yo").status_code == 200

    cambiar(admin, f"UPDATE sesiones SET {cambio} WHERE usuario_id = :u", u=datos["medico"])
    assert cliente.get("/api/auth/yo").status_code == 401


def test_usar_la_sesion_reinicia_la_inactividad(admin, cliente, datos):
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    retrasar = "UPDATE sesiones SET usada_en = now() - interval '11 hours' WHERE usuario_id = :u"
    cambiar(admin, retrasar, u=datos["medico"])
    assert cliente.get("/api/auth/yo").status_code == 200
    cuando = uno(admin, "SELECT usada_en FROM sesiones WHERE usuario_id = :u", u=datos["medico"])
    assert datetime.now(UTC) - cuando < timedelta(minutes=1)


def test_cambiar_contrasena_cierra_las_demas_sesiones(app_real, datos):
    celular, computadora = cliente_de(app_real), cliente_de(app_real)
    for c in (celular, computadora):
        assert entrar(c, datos["correo_medico"]).status_code == 200
    nueva = "otra-contrasena-ficticia"
    cuerpo = {"actual": CLAVE, "nueva": nueva}
    assert celular.post("/api/auth/contrasena", json=cuerpo).status_code == 204

    assert celular.get("/api/auth/yo").status_code == 200
    assert computadora.get("/api/auth/yo").status_code == 401
    assert entrar(computadora, datos["correo_medico"]).status_code == 401
    assert entrar(computadora, datos["correo_medico"], nueva).status_code == 200


def test_cambiar_contrasena_exige_la_actual(admin, cliente, datos):
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    cuerpo = {"actual": "no-es-la-actual", "nueva": "otra-contrasena-ficticia"}
    codigos = [cliente.post("/api/auth/contrasena", json=cuerpo).status_code for _ in range(6)]

    # Con una sesión robada tampoco se puede adivinar sin límite.
    assert codigos == [403] * 5 + [429]
    guardado = uno(admin, "SELECT contrasena_hash FROM usuarios WHERE id = :u", u=datos["medico"])
    assert guardado == HASH


def test_el_limite_del_cambio_de_contrasena_no_depende_de_la_ip(app_real, datos, monkeypatch):
    dueno = cliente_de(app_real)
    assert entrar(dueno, datos["correo_medico"]).status_code == 200
    cuerpo = {"actual": "no-es-la-actual", "nueva": "otra-contrasena-ficticia"}

    def desde_otra_ip() -> int:
        ladron = cliente_de(app_real)
        ladron.cookies.set(COOKIE, dueno.cookies[COOKIE])
        return ladron.post("/api/auth/contrasena", json=cuerpo).status_code

    assert [desde_otra_ip() for _ in range(6)] == [403] * 5 + [429]
    # Quien entra de nuevo con su contraseña no queda bloqueado por eso.
    otra = cliente_de(app_real)
    assert entrar(otra, datos["correo_medico"]).status_code == 200
    assert otra.post("/api/auth/contrasena", json=cuerpo).status_code == 403
    monkeypatch.setattr(settings, "login_techo_ip", 1)
    assert otra.post("/api/auth/contrasena", json=cuerpo).status_code == 429


@pytest.mark.parametrize("cambio", ["contrasena", "desactivar"])
def test_un_login_en_curso_no_sobrevive_al_cambio(admin, app_real, datos, monkeypatch, cambio):
    """S4: el login ya verificó la contraseña anterior cuando llega el cambio."""
    victima, atacante = cliente_de(app_real), cliente_de(app_real)
    assert entrar(victima, datos["correo_medico"]).status_code == 200
    verificada, seguir = Event(), Event()
    real = auth.verificar_hash

    def con_pausa(guardado, contrasena):
        resultado = real(guardado, contrasena)
        if not verificada.is_set():
            verificada.set()
            seguir.wait(10)
        return resultado

    monkeypatch.setattr(auth, "verificar_hash", con_pausa)
    with ThreadPoolExecutor(1) as hilo:
        en_curso = hilo.submit(entrar, atacante, datos["correo_medico"])
        try:
            assert verificada.wait(10)
            if cambio == "contrasena":
                cuerpo = {"actual": CLAVE, "nueva": "otra-contrasena-ficticia"}
                assert victima.post("/api/auth/contrasena", json=cuerpo).status_code == 204
            else:
                cambiar(
                    admin, "UPDATE usuarios SET activo = false WHERE id = :u", u=datos["medico"]
                )
        finally:
            seguir.set()
        assert en_curso.result(10).status_code == 401
    assert atacante.get("/api/auth/yo").status_code == 401


def test_escritura_de_otro_origen_se_rechaza(admin, cliente, datos):
    credenciales = {"correo": datos["correo_medico"], "contrasena": CLAVE}
    for origen in ("https://malo.test", "null", f"{ORIGEN}.malo.test", ""):
        respuesta = cliente.post("/api/auth/login", json=credenciales, headers={"Origin": origen})
        assert respuesta.status_code == 403, origen
    del cliente.headers["Origin"]
    assert cliente.post("/api/auth/login", json=credenciales).status_code == 403
    assert sesiones_de(admin, datos["medico"]) == 0

    cliente.headers["Origin"] = ORIGEN
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    malo = {"Origin": "https://malo.test"}
    assert cliente.post("/api/auth/logout", headers=malo).status_code == 403
    assert cliente.get("/api/auth/yo").status_code == 200  # la sesión sigue viva


# --- Roles --------------------------------------------------------------------------------------


def test_usuario_tiene_un_rol_y_un_consultorio(admin, cliente, datos):
    assert entrar(cliente, datos["correo_asistente"]).status_code == 200
    yo = cliente.get("/api/auth/yo").json()
    assert (yo["rol"], yo["consultorio_id"]) == ("asistente", str(datos["consultorio"]))
    for cambio in ("rol = 'administrador'", "rol = NULL", "consultorio_id = NULL"):
        with pytest.raises(DBAPIError):
            cambiar(admin, f"UPDATE usuarios SET {cambio} WHERE id = :u", u=datos["asistente"])


def test_rol_y_consultorio_no_se_toman_del_cliente(admin, cliente, datos):
    ajeno = str(uuid.uuid4())
    colado = {"correo": datos["correo_asistente"], "contrasena": CLAVE, "rol": "medico"}
    assert cliente.post("/api/auth/login", json=colado).status_code == 422

    assert entrar(cliente, datos["correo_asistente"]).status_code == 200
    yo = cliente.get(
        f"/api/auth/yo?rol=medico&consultorio_id={ajeno}",
        headers={"X-Consultorio-Id": ajeno, "X-Rol": "medico"},
    ).json()
    assert (yo["rol"], yo["consultorio_id"]) == ("asistente", str(datos["consultorio"]))
    # El rol es el vigente en `usuarios`, no el que había al entrar.
    cambiar(admin, "UPDATE usuarios SET rol = 'medico' WHERE id = :u", u=datos["asistente"])
    assert cliente.get("/api/auth/yo").json()["rol"] == "medico"


def test_todo_endpoint_declara_permiso():
    for metodo, ruta in rutas_de_la_api():
        if (metodo, ruta.path) not in permisos.PUBLICOS:
            assert deps.permiso_declarado(ruta) is not None, f"{metodo} {ruta.path}"

    router = APIRouter()
    router.add_api_route("/api/olvidado", lambda: None)
    router.add_api_route(
        "/api/declarado", lambda: None, dependencies=[Depends(deps.requiere("paciente", "leer"))]
    )
    olvidado, declarado = router.routes
    assert deps.permiso_declarado(olvidado) is None
    assert deps.permiso_declarado(declarado) == ("paciente", "leer")
    with pytest.raises(KeyError):
        deps.requiere("recurso_mal_escrito", "leer")


# Fila de permisos.md -> recurso en el código.
FILAS = {
    "Consultorio (datos)": "consultorio",
    "Usuario: invitar, desactivar, cambiar rol": "usuario_administrar",
    "Usuario: lista del consultorio": "usuario_lista",
    "Usuario: su propio perfil y contraseña": "perfil_propio",
    "Solicitud": "solicitud",
    "Paciente": "paciente",
    "Cita": "cita",
    "Consulta: capturar borrador y dictado": "consulta",
    "Consulta: firmar (solo la propia)": "consulta_firmar",
    "Consulta: adenda": "consulta_adenda",
    "Receta": "receta",
    "Caso / Cirugía": "caso",
    "TrámiteAseguradora": "tramite",
    "Documento": "documento",
    "LigaDocumentos: generar, revocar": "liga_documentos",
    "PerfilFiscal / Factura": "factura",
    "Cargo / Pago": "cargo_pago",
    "Caja / Corte": "caja",
    "NotaInterna / Pendiente": "nota_interna",
    "Bitácora / SolicitudIA: leer la auditoría": "bitacora",
    "Consentimiento": "consentimiento",
    "Aviso de privacidad (texto vigente)": "aviso_privacidad",
}


def matriz_escrita() -> dict[tuple[str, str], set[str]]:
    letras = {"L": "leer", "C": "crear", "E": "editar"}
    texto = (RAIZ / "docs/specs/001-acceso/permisos.md").read_text()
    matriz = {}
    for renglon in texto.splitlines():
        celdas = [c.strip() for c in renglon.strip("|").split("|")]
        if not renglon.startswith("| ") or celdas[0] == "Recurso":
            continue
        recurso = FILAS[re.sub(r" \(\d\)$", "", celdas[0])]
        for rol, celda in (("medico", celdas[1]), ("asistente", celdas[2])):
            matriz[recurso, rol] = {letras[x] for x in re.findall(r"\b[LCE]\b", celda)}
    return matriz


def test_permisos_por_rol_siguen_la_matriz(app_real, motor_app, admin, datos):
    escrita = matriz_escrita()
    assert len(escrita) == 2 * len(FILAS)
    prueba = FastAPI()
    prueba.dependency_overrides[get_engine] = lambda: motor_app
    for recurso in FILAS.values():
        for accion in ("leer", "crear", "editar"):
            prueba.add_api_route(
                f"/{recurso}/{accion}", lambda: "ok",
                dependencies=[Depends(deps.requiere(recurso, accion))],
            )  # fmt: skip
    for rol in ("medico", "asistente"):
        puerta = cliente_de(app_real)
        assert entrar(puerta, datos[f"correo_{rol}"]).status_code == 200
        cliente = cliente_de(prueba)
        cliente.cookies.set(COOKIE, puerta.cookies[COOKIE])
        for recurso in FILAS.values():
            for accion in ("leer", "crear", "editar"):
                esperado = 200 if accion in escrita[recurso, rol] else 403
                codigo = cliente.get(f"/{recurso}/{accion}").status_code
                assert codigo == esperado, f"{rol} {accion} {recurso}"

"""Aislamiento por consultorio (QRX-009, spec 001 C1–C5 y firma R2/R5) con dos consultorios."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app import deps
from app.config import settings
from app.db import SesionApp, fijar_consultorio, get_engine
from app.models.agenda import Paciente, Poliza
from app.models.expediente import Consulta
from app.services import permisos
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    COOKIE,
    ROL_PRUEBA,
    admin,
    app_real,
    cambiar,
    cliente,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    insertar,
    motor_app,
    uno,
)

# ruff: noqa: F811


@pytest.fixture
def otro(admin):
    return crear_consultorio(admin)


@pytest.fixture
def expediente(motor_app, app_real):
    """Rutas mínimas de prueba sobre las dependencias reales; las de verdad son de otras tareas."""
    prueba = FastAPI()
    prueba.dependency_overrides[get_engine] = lambda: motor_app

    @prueba.get("/pacientes/{id_}", dependencies=[Depends(deps.requiere("paciente", "leer"))])
    def leer(id_: uuid.UUID, db: deps.BaseDatos, c: deps.ConsultorioActual):
        return deps.del_consultorio(db, Paciente, id_, c).nombre

    @prueba.get("/pacientes", dependencies=[Depends(deps.requiere("paciente", "leer"))])
    def listar_sin_filtro(db: deps.BaseDatos):
        return [str(i) for i in db.scalars(select(Paciente.id))]

    @prueba.patch("/pacientes/{id_}", dependencies=[Depends(deps.requiere("paciente", "editar"))])
    def editar(id_: uuid.UUID, db: deps.BaseDatos, c: deps.ConsultorioActual):
        deps.del_consultorio(db, Paciente, id_, c).nombre = "Cambiado"
        db.commit()

    @prueba.post("/polizas/{id_}", dependencies=[Depends(deps.requiere("paciente", "crear"))])
    def poliza(id_: uuid.UUID, db: deps.BaseDatos, c: deps.ConsultorioActual):
        paciente = deps.del_consultorio(db, Paciente, id_, c)
        db.add(Poliza(consultorio_id=c, paciente_id=paciente.id, aseguradora="AXA", numero="F-1"))
        db.commit()

    @prueba.post(
        "/consultas/{id_}/firmar", dependencies=[Depends(deps.requiere("consulta_firmar", "crear"))]
    )
    def firmar(
        id_: uuid.UUID, db: deps.BaseDatos, c: deps.ConsultorioActual, yo: deps.UsuarioActual
    ):
        nota = deps.del_consultorio(db, Consulta, id_, c)
        deps.exigir_autor(yo, nota.medico_id)
        nota.firmada_en = datetime.now(UTC)
        nota.estado, nota.firmada_por, nota.huella_sha256 = "firmada", yo.id, "ficticia"
        db.commit()

    return prueba


@pytest.fixture
def como(app_real, expediente):
    def _como(correo: str):
        puerta = cliente_de(app_real)
        assert entrar(puerta, correo).status_code == 200
        cliente = cliente_de(expediente)
        cliente.cookies.set(COOKIE, puerta.cookies[COOKIE])
        return cliente

    return _como


def nueva_nota(admin, datos) -> uuid.UUID:
    with admin.begin() as c:
        return insertar(
            c, "consultas", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            medico_id=datos["medico"],
        )  # fmt: skip


def estado(admin, nota) -> str:
    return uno(admin, "SELECT estado FROM consultas WHERE id = :n", n=nota)


def test_asistente_no_puede_firmar_notas(admin, como, datos):
    nota = nueva_nota(admin, datos)
    assert como(datos["correo_asistente"]).post(f"/consultas/{nota}/firmar").status_code == 403
    assert estado(admin, nota) == "borrador"


def test_solo_el_autor_firma_su_nota(admin, como, datos):
    nota = nueva_nota(admin, datos)
    cambiar(admin, "UPDATE usuarios SET rol = 'medico' WHERE id = :u", u=datos["asistente"])
    colega = como(datos["correo_asistente"])
    assert colega.post(f"/consultas/{nota}/firmar").status_code == 403
    assert estado(admin, nota) == "borrador"

    assert como(datos["correo_medico"]).post(f"/consultas/{nota}/firmar").status_code == 200
    assert estado(admin, nota) == "firmada"


def test_usuario_no_ve_pacientes_de_otro_consultorio(admin, como, datos, otro):
    yo = como(datos["correo_medico"])
    assert yo.get(f"/pacientes/{datos['paciente']}").status_code == 200

    ajeno, inexistente = (yo.get(f"/pacientes/{i}") for i in (otro["paciente"], uuid.uuid4()))
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.text == inexistente.text
    assert yo.patch(f"/pacientes/{otro['paciente']}").status_code == 404
    nombre = uno(admin, "SELECT nombre FROM pacientes WHERE id = :p", p=otro["paciente"])
    assert nombre == "Paciente Ficticia"


def test_el_filtro_del_servicio_protege_aunque_falte_rls(admin, datos, otro):
    """Con el dueño de la base RLS no actúa: aquí solo queda la primera capa."""
    with SesionApp(admin) as db:
        propio = deps.del_consultorio(db, Paciente, datos["paciente"], datos["consultorio"])
        assert propio.id == datos["paciente"]
        with pytest.raises(HTTPException) as error:
            deps.del_consultorio(db, Paciente, otro["paciente"], datos["consultorio"])
    assert error.value.status_code == 404


def test_referencia_a_otro_consultorio_se_rechaza(admin, motor_app, como, datos, otro):
    yo = como(datos["correo_asistente"])
    assert yo.post(f"/polizas/{datos['paciente']}").status_code == 200
    assert yo.post(f"/polizas/{otro['paciente']}").status_code == 404
    # Aunque el servicio olvide comprobarlo, la base lo rechaza.
    with SesionApp(motor_app) as db:
        fijar_consultorio(db, datos["consultorio"])
        db.add(
            Poliza(
                consultorio_id=datos["consultorio"], paciente_id=otro["paciente"],
                aseguradora="AXA", numero="F-2",
            )
        )  # fmt: skip
        with pytest.raises(IntegrityError):
            db.commit()
    cuenta = "SELECT count(*) FROM polizas WHERE paciente_id = :p"
    assert uno(admin, cuenta, p=otro["paciente"]) == 0


def test_rls_oculta_filas_sin_filtro_en_el_servicio(motor_app, como, datos, otro):
    assert como(datos["correo_medico"]).get("/pacientes").json() == [str(datos["paciente"])]

    with SesionApp(motor_app) as db:
        ver = lambda: list(db.scalars(select(Paciente.id)))
        fijar_consultorio(db, datos["consultorio"])
        assert ver() == [datos["paciente"]]
        db.commit()
        assert ver() == [datos["paciente"]]  # se vuelve a fijar en cada transacción
        fijar_consultorio(db, otro["consultorio"])
        assert ver() == [otro["paciente"]]
    # La conexión regresa al pool sin el consultorio de quien la usó antes.
    with SesionApp(motor_app) as db:
        assert list(db.scalars(select(Paciente.id))) == []


def test_sin_consultorio_fijado_no_hay_filas(motor_app, datos):
    with SesionApp(motor_app) as db:
        for tabla in ("pacientes", "usuarios", "sesiones", "invitaciones", "consultorios"):
            assert db.scalar(text(f"SELECT count(*) FROM {tabla}")) == 0, tabla
        db.add(Paciente(consultorio_id=datos["consultorio"], nombre="Intruso"))
        with pytest.raises(DBAPIError) as error:
            db.commit()
        assert error.value.orig.sqlstate == "42501"


def test_las_funciones_previas_a_la_sesion_son_estrechas(admin, motor_app, datos):
    """ADR 0003: dueño `quirox_auth`, `search_path` fijo y nada para `PUBLIC`."""
    with admin.connect() as c:
        filas = c.execute(
            text(
                "SELECT p.proname, p.prosecdef, pg_get_userbyid(p.proowner), p.proconfig, "
                "EXISTS (SELECT 1 FROM aclexplode(p.proacl) a WHERE a.grantee = 0), "
                "has_function_privilege('quirox_app', p.oid, 'EXECUTE') "
                "FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace "
                "AND p.proname LIKE 'auth\\_%'"
            )
        ).all()
        escribe = c.execute(
            text(
                "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
                "WHERE grantee = 'quirox_auth' AND privilege_type <> 'SELECT'"
            )
        ).all()
        puede_crear = c.scalar(
            text("SELECT has_schema_privilege('quirox_auth', 'public', 'CREATE')")
        )
    assert {f[0] for f in filas} == {
        "auth_usuario_por_correo", "auth_sesion", "auth_invitacion", "auth_liga",
        "auth_consultorio_por_slug",
    }  # fmt: skip
    for nombre, definer, dueno, config, publico, app_ejecuta in filas:
        assert (definer, dueno, publico, app_ejecuta) == (True, "quirox_auth", False, True), nombre
        assert config == ["search_path=pg_catalog, public, pg_temp"], nombre
    assert escribe == []
    assert not puede_crear

    with SesionApp(motor_app) as db:
        slug = uno(admin, "SELECT slug FROM consultorios WHERE id = :c", c=datos["consultorio"])
        hallado = db.scalar(text("SELECT * FROM auth_consultorio_por_slug(:s)"), {"s": slug})
        assert hallado == datos["consultorio"]


def test_invitacion_y_liga_solo_se_resuelven_si_estan_vigentes(admin, motor_app, datos):
    c_id = datos["consultorio"]
    with admin.begin() as c:
        vence = c.scalar(text("SELECT now() + interval '1 hour'"))
        insertar(
            c, "invitaciones", consultorio_id=c_id, creada_por=datos["medico"], rol="asistente",
            correo="nueva@ejemplo.test", token_hash=f"i-{c_id}", expira_en=vence,
        )  # fmt: skip
        insertar(
            c, "ligas_documentos", consultorio_id=c_id, creada_por=datos["medico"],
            paciente_id=datos["paciente"], token_hash=f"l-{c_id}", expira_en=vence,
        )  # fmt: skip

    def vigente(funcion: str, token: str) -> bool:
        with SesionApp(motor_app) as db:
            fila = db.execute(text(f"SELECT * FROM {funcion}(:t)"), {"t": token}).first()
            return fila is not None and fila.consultorio_id == c_id

    casos = (("auth_invitacion", "invitaciones", "i"), ("auth_liga", "ligas_documentos", "l"))
    for funcion, tabla, letra in casos:
        token = f"{letra}-{c_id}"
        assert vigente(funcion, token)
        assert not vigente(funcion, "inventado")
        for columna, valor in (("revocada_en", "now()"), ("expira_en", "now()")):
            antes = "NULL" if columna == "revocada_en" else "now() + interval '1 hour'"
            sql = "UPDATE {} SET {} = {} WHERE token_hash = :t"
            cambiar(admin, sql.format(tabla, columna, valor), t=token)
            assert not vigente(funcion, token), f"{tabla}.{columna}"
            cambiar(admin, sql.format(tabla, columna, antes), t=token)
    cambiar(admin, "UPDATE usuarios SET activo = false WHERE id = :u", u=datos["medico"])
    assert not vigente("auth_invitacion", f"i-{c_id}")  # quien invitó ya no está activo


@pytest.mark.parametrize(
    "ventaja",
    [
        f"ALTER ROLE {ROL_PRUEBA} BYPASSRLS",
        f"ALTER ROLE {ROL_PRUEBA} SUPERUSER",
        f"GRANT quirox_auth TO {ROL_PRUEBA}",
        f"GRANT quirox_owner TO {ROL_PRUEBA}",
        f"GRANT CREATE ON SCHEMA public TO {ROL_PRUEBA}",
    ],
)
def test_ready_falla_si_el_rol_de_la_base_evade_rls(admin, cliente, ventaja):
    quitar = {
        "BYPASSRLS": f"ALTER ROLE {ROL_PRUEBA} NOBYPASSRLS",
        "SUPERUSER": f"ALTER ROLE {ROL_PRUEBA} NOSUPERUSER",
    }.get(ventaja.split()[-1], ventaja.replace("GRANT", "REVOKE").replace(" TO ", " FROM "))
    assert cliente.get("/api/ready").status_code == 200
    cambiar(admin, ventaja)
    try:
        assert cliente.get("/api/ready").status_code == 503
    finally:
        cambiar(admin, quitar)
    assert cliente.get("/api/ready").status_code == 200


def test_ready_falla_si_la_aplicacion_se_conecta_como_dueno(app_real, admin):
    app_real.dependency_overrides[get_engine] = lambda: admin
    assert cliente_de(app_real).get("/api/ready").status_code == 503
    # Cambiar de rol dentro de la conexión no basta: `RESET ROLE` lo deshace.
    disfrazado = create_engine(
        make_url(settings.database_url), connect_args={"options": "-c role=quirox_app"}
    )
    app_real.dependency_overrides[get_engine] = lambda: disfrazado
    try:
        assert cliente_de(app_real).get("/api/ready").status_code == 503
    finally:
        disfrazado.dispose()


def test_ready_falla_si_el_privilegio_llega_por_otro_rol(admin, cliente):
    poder = "quirox_prueba_poder"
    cambiar(admin, f"DROP ROLE IF EXISTS {poder}")
    cambiar(admin, f"CREATE ROLE {poder} NOLOGIN BYPASSRLS")
    try:
        assert cliente.get("/api/ready").status_code == 200
        cambiar(admin, f"GRANT {poder} TO {ROL_PRUEBA}")
        assert cliente.get("/api/ready").status_code == 503
    finally:
        cambiar(admin, f"DROP ROLE {poder}")


def test_con_una_cuenta_que_evade_rls_no_se_atiende_a_nadie(app_real, admin, datos):
    app_real.dependency_overrides[get_engine] = lambda: admin
    assert entrar(cliente_de(app_real), datos["correo_medico"]).status_code == 503
    sesiones = "SELECT count(*) FROM sesiones WHERE usuario_id = :u"
    assert uno(admin, sesiones, u=datos["medico"]) == 0


def test_la_lista_publica_es_cerrada():
    assert permisos.PUBLICOS == {
        ("GET", "/api/health"),
        ("GET", "/api/ready"),
        ("POST", "/api/auth/login"),
        ("POST", "/api/invitaciones/aceptar"),
        ("GET", "/api/ligas/{token}"),
        ("POST", "/api/ligas/{token}/documentos"),
        ("POST", "/api/solicitudes"),
    }

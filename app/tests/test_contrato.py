"""Contrato de datos (QRX-007): migración, restricciones de la base y datos semilla."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from app.config import settings

RAIZ = Path(__file__).resolve().parents[2]

TABLAS = {
    "consultorios", "usuarios", "sesiones", "invitaciones", "intentos_login", "ligas_documentos",
    "sedes", "solicitudes", "pacientes", "polizas", "perfiles_fiscales", "citas", "casos",
    "consultas", "adendas", "recetas", "receta_medicamentos", "recetas_frecuentes",
    "archivos", "documentos", "audios_dictado", "avisos_privacidad", "consentimientos",
    "solicitudes_ia", "facturas", "notas_internas", "pendientes", "contadores",
    "cargos", "lineas_cargo", "pagos", "aplicaciones", "llaves_idempotencia",
    "cajas_aperturas", "cortes", "cortes_formas", "tramites", "tramite_historial",
    "bitacora", "eventos",
}  # fmt: skip
SIN_RLS = {"intentos_login", "alembic_version"}


def alembic_config() -> Config:
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "migrations"))
    return config


@pytest.fixture(scope="module")
def engine():
    command.upgrade(alembic_config(), "head")
    motor = create_engine(settings.database_url)
    yield motor
    motor.dispose()


@pytest.fixture
def db(engine):
    """Transacción que siempre se revierte."""
    with engine.connect() as conexion:
        transaccion = conexion.begin()
        yield conexion
        transaccion.rollback()


def tablas_de(motor) -> set[str]:
    return set(inspect(motor).get_table_names())


def insertar(conexion, tabla: str, **valores) -> uuid.UUID:
    valores.setdefault("id", uuid.uuid4())
    columnas = ", ".join(valores)
    marcas = ", ".join(f":{c}" for c in valores)
    conexion.execute(text(f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas})"), valores)
    return valores["id"]


def falla_con(conexion, sqlstate: str, accion) -> None:
    punto = conexion.begin_nested()
    with pytest.raises(DBAPIError) as error:
        accion()
    punto.rollback()
    assert error.value.orig.sqlstate == sqlstate


def consultorio_con_paciente(conexion) -> dict:
    c = insertar(conexion, "consultorios", nombre="Ficticio", slug=uuid.uuid4().hex)
    medico = insertar(
        conexion, "usuarios", consultorio_id=c, correo=f"{uuid.uuid4().hex}@ejemplo.test",
        nombre="Dra. Ficticia", contrasena_hash="!", rol="medico",
    )  # fmt: skip
    sede = insertar(conexion, "sedes", consultorio_id=c, nombre="Sede ficticia")
    paciente = insertar(conexion, "pacientes", consultorio_id=c, nombre="Paciente Ficticia")
    return {"consultorio": c, "medico": medico, "sede": sede, "paciente": paciente}


def cita(conexion, datos: dict, inicio: datetime, minutos: int = 60, **extra) -> uuid.UUID:
    return insertar(
        conexion, "citas", consultorio_id=datos["consultorio"], medico_id=datos["medico"],
        sede_id=datos["sede"], paciente_id=datos["paciente"], inicio=inicio,
        fin=inicio + timedelta(minutes=minutos), tipo="consulta", **extra,
    )  # fmt: skip


def test_migracion_sube_y_baja_sin_errores(engine):
    assert TABLAS <= tablas_de(engine)
    engine.dispose()
    command.downgrade(alembic_config(), "base")
    assert not TABLAS & tablas_de(engine)
    engine.dispose()
    command.upgrade(alembic_config(), "head")
    assert TABLAS <= tablas_de(engine)


def test_base_rechaza_dos_citas_empalmadas_del_mismo_medico(engine, db):
    assert "citas" in tablas_de(engine)
    datos = consultorio_con_paciente(db)
    diez = datetime(2027, 3, 1, 10, tzinfo=UTC)
    cita(db, datos, diez)
    falla_con(db, "23P01", lambda: cita(db, datos, diez + timedelta(minutes=30)))
    cita(db, datos, diez + timedelta(hours=1))  # pegada, sin empalme: [inicio, fin)
    cita(db, datos, diez, estado="cancelada")
    falla_con(db, "23514", lambda: cita(db, datos, diez + timedelta(days=1), minutos=0))


def test_montos_se_guardan_como_enteros_en_centavos(engine, db):
    filas = db.execute(
        text(
            "SELECT table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public'"
        )
    ).all()
    montos = {(t, c): tipo for t, c, tipo in filas if c.endswith("_centavos")}
    assert ("pagos", "monto_centavos") in montos
    assert ("lineas_cargo", "precio_centavos") in montos
    assert set(montos.values()) == {"bigint"}
    assert not [(t, c) for t, c, tipo in filas if tipo in ("real", "double precision", "money")]

    from app.schemas.cobros import PagoCrear

    base = {"paciente_id": uuid.uuid4(), "pagador": "paciente", "forma": "efectivo"}
    assert PagoCrear(**base, monto_centavos=80000).monto_centavos == 80000
    for malo in (800.5, "80000", 80000.0, 0, -1):
        with pytest.raises(ValidationError):
            PagoCrear(**base, monto_centavos=malo)


def test_datos_semilla_cargan_el_caso_de_referencia(engine):
    from app.fixtures.semilla import cargar

    ids = cargar(engine)
    assert set(ids) >= {"consultorio", "paciente", "cita", "caso", "cargo", "tramite"}
    assert cargar(engine) == ids  # correrla dos veces no duplica
    with engine.connect() as conexion:
        uno = lambda sql, **p: conexion.execute(text(sql), p).one()
        poliza = uno("SELECT aseguradora FROM polizas WHERE paciente_id = :id", id=ids["paciente"])
        caso = uno("SELECT procedimiento FROM casos WHERE id = :id", id=ids["caso"])
        total = uno(
            "SELECT sum(cantidad * precio_centavos) FROM lineas_cargo WHERE cargo_id = :id",
            id=ids["cargo"],
        )
        tramite = uno("SELECT modalidad, estado FROM tramites WHERE id = :id", id=ids["tramite"])
    assert poliza[0] == "AXA"
    assert caso[0] == "Colecistectomía laparoscópica"
    assert total[0] == 4500000  # caso R1 de la spec 003
    assert tuple(tramite) == ("pago_directo", "borrador")


def test_toda_tabla_tiene_rls_forzado_y_politica(engine, db):
    filas = db.execute(
        text(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
            "EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid) "
            "FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'"
        )
    ).all()
    assert TABLAS <= {f[0] for f in filas}
    assert not [f[0] for f in filas if f[0] not in SIN_RLS and not all(f[1:])]


def test_la_aplicacion_solo_ve_su_consultorio(engine, db):
    assert "pacientes" in tablas_de(engine)
    uno = consultorio_con_paciente(db)
    otro = consultorio_con_paciente(db)
    db.execute(text("SET LOCAL ROLE quirox_app"))
    contar = lambda: db.execute(text("SELECT count(*) FROM pacientes")).scalar_one()
    assert contar() == 0  # sin consultorio fijado
    db.execute(
        text("SELECT set_config('app.consultorio_id', :c, true)"), {"c": str(uno["consultorio"])}
    )
    assert contar() == 1
    falla_con(
        db, "42501",
        lambda: insertar(
            db, "pacientes", consultorio_id=otro["consultorio"], nombre="Intruso"
        ),
    )  # fmt: skip
    # Una referencia a otro consultorio no pasa aunque RLS no revise las llaves foráneas.
    falla_con(
        db, "23503",
        lambda: insertar(
            db, "polizas", consultorio_id=uno["consultorio"], paciente_id=otro["paciente"],
            aseguradora="AXA", numero="X",
        ),
    )  # fmt: skip


def test_el_libro_y_la_bitacora_son_solo_de_agregar(engine, db):
    assert "pagos" in tablas_de(engine)
    for tabla in ("cargos", "lineas_cargo", "pagos", "aplicaciones", "cortes", "bitacora"):
        for permiso in ("UPDATE", "DELETE"):
            concedido = db.execute(
                text("SELECT has_table_privilege('quirox_app', :t, :p)"),
                {"t": tabla, "p": permiso},
            ).scalar_one()
            assert not concedido, f"{tabla}: {permiso}"


def test_una_nota_firmada_no_se_edita(engine, db):
    assert "consultas" in tablas_de(engine)
    datos = consultorio_con_paciente(db)
    nota = insertar(
        db, "consultas", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
        medico_id=datos["medico"],
    )  # fmt: skip
    db.execute(
        text(
            "UPDATE consultas SET estado = 'firmada', firmada_en = now(), firmada_por = :m, "
            "huella_sha256 = 'x' WHERE id = :id"
        ),
        {"m": datos["medico"], "id": nota},
    )
    for sql in ("UPDATE consultas SET plan = 'otro' WHERE id = :id",
                "DELETE FROM consultas WHERE id = :id"):  # fmt: skip
        falla_con(db, "23001", lambda sql=sql: db.execute(text(sql), {"id": nota}))


def test_una_propuesta_de_ia_no_se_reescribe(engine, db):
    datos = consultorio_con_paciente(db)
    propuesta = insertar(
        db, "solicitudes_ia", consultorio_id=datos["consultorio"], funcion="dictado_nota",
        usuario_id=datos["medico"], recurso_tipo="consulta", recurso_id=uuid.uuid4(),
        proveedor="fake", modelo="fake", version_instrucciones="1", estado_tecnico="ok",
        entrada_sha256="x",
    )  # fmt: skip

    def cambiar(asignacion: str):
        db.execute(
            text(f"UPDATE solicitudes_ia SET {asignacion} WHERE id = :id"), {"id": propuesta}
        )

    falla_con(db, "23001", lambda: cambiar("entrada_sha256 = 'otro'"))
    cambiar("resultado = 'aceptada'")
    falla_con(db, "23001", lambda: cambiar("resultado = 'descartada'"))


def test_la_aplicacion_no_fecha_ni_reescribe_lo_asentado(engine, db):
    def puede(tabla: str, columna: str, permiso: str) -> bool:
        return db.execute(
            text("SELECT has_column_privilege('quirox_app', :t, :c, :p)"),
            {"t": tabla, "c": columna, "p": permiso},
        ).scalar_one()

    for tabla, columna in (("consentimientos", "secuencia"), ("consentimientos", "registrado_en"),
                           ("avisos_privacidad", "vigente_desde"), ("pagos", "recibido_en"),
                           ("bitacora", "creada_en"), ("recetas", "estado"),
                           ("recetas", "motivo_cancelacion")):  # fmt: skip
        assert not puede(tabla, columna, "INSERT"), f"{tabla}.{columna}"
    for tabla, columna in (("archivos", "sha256"), ("archivos", "clave_almacen"),
                           ("recetas", "copia_paciente"), ("receta_medicamentos", "dosis")):  # fmt: skip
        assert not puede(tabla, columna, "UPDATE"), f"{tabla}.{columna}"
    assert puede("recetas", "estado", "UPDATE")
    assert puede("archivos", "escaneo", "UPDATE")


def como_aplicacion(conexion, datos: dict) -> None:
    conexion.execute(text("SET LOCAL ROLE quirox_app"))
    conexion.execute(
        text("SELECT set_config('app.consultorio_id', :c, true)"), {"c": str(datos["consultorio"])}
    )


def test_una_receta_emitida_o_cancelada_no_admite_mas_medicamentos(engine):
    """Emitir y cancelar ocurren en transacciones distintas, así que esta prueba sí confirma."""
    with engine.begin() as conexion:
        datos = consultorio_con_paciente(conexion)
        nota = insertar(
            conexion, "consultas", consultorio_id=datos["consultorio"],
            paciente_id=datos["paciente"], medico_id=datos["medico"],
        )  # fmt: skip

    def agregar(conexion, receta: uuid.UUID, orden: int):
        insertar(
            conexion, "receta_medicamentos", consultorio_id=datos["consultorio"],
            receta_id=receta, orden=orden, generico="Ketorolaco", presentacion="10 mg",
            dosis="1", via="oral", frecuencia="cada 8 h", duracion="3 días",
        )  # fmt: skip

    with engine.begin() as conexion:
        como_aplicacion(conexion, datos)
        receta = insertar(
            conexion, "recetas", consultorio_id=datos["consultorio"], folio="R-1",
            consulta_id=nota, paciente_id=datos["paciente"], medico_id=datos["medico"],
            copia_emisor="{}", copia_paciente="{}",
        )  # fmt: skip
        agregar(conexion, receta, 1)
        with conexion.begin_nested():
            agregar(conexion, receta, 2)  # un savepoint sigue siendo la misma emisión
    with engine.begin() as conexion:
        como_aplicacion(conexion, datos)
        falla_con(conexion, "23001", lambda: agregar(conexion, receta, 3))
        conexion.execute(
            text(
                "UPDATE recetas SET estado = 'cancelada', cancelada_en = now(), "
                "motivo_cancelacion = 'error' WHERE id = :id"
            ),
            {"id": receta},
        )
    with engine.begin() as conexion:
        como_aplicacion(conexion, datos)
        falla_con(conexion, "23001", lambda: agregar(conexion, receta, 3))


def test_un_corte_cerrado_no_admite_mas_formas(engine):
    with engine.begin() as conexion:
        datos = consultorio_con_paciente(conexion)

    def forma(conexion, corte: uuid.UUID, nombre: str):
        insertar(
            conexion, "cortes_formas", consultorio_id=datos["consultorio"], corte_id=corte,
            forma=nombre, esperado_centavos=0, contado_centavos=0, diferencia_centavos=0,
        )  # fmt: skip

    with engine.begin() as conexion:
        como_aplicacion(conexion, datos)
        corte = insertar(
            conexion, "cortes", consultorio_id=datos["consultorio"], fecha="2027-03-01",
            cerrado_por=datos["medico"],
        )  # fmt: skip
        forma(conexion, corte, "efectivo")
    with engine.begin() as conexion:
        como_aplicacion(conexion, datos)
        falla_con(conexion, "23001", lambda: forma(conexion, corte, "tarjeta"))


def test_la_lectura_de_una_consulta_conserva_sus_signos_vitales():
    from app.models.expediente import Consulta
    from app.schemas.expediente import ConsultaLeer

    ids = {c: uuid.uuid4() for c in ("id", "paciente_id", "medico_id")}
    nota = Consulta(**ids, estado="borrador", version=1, diagnosticos=[], fc=88, peso_kg=72)
    with pytest.raises(ValidationError, match="adendas"):  # sin adendas falla; no se inventa vacío
        ConsultaLeer.model_validate(nota)
    nota.adendas = []
    signos = ConsultaLeer.model_validate(nota).signos_vitales
    assert (signos.fc, signos.peso_kg, signos.fr) == (88, 72, None)


def test_ningun_schema_de_lectura_oculta_un_campo_que_su_tabla_no_tiene():
    """Un campo que no sale de la tabla debe ser obligatorio: así su falta es un error visible."""
    from app.models.base import Base
    from app.schemas import acceso, agenda, cobros, expediente, sistema
    from app.schemas.base import Salida

    otro_nombre = {"Liga": "LigaDocumentos", "Linea": "LineaCargo"}
    clases = [
        c for m in (acceso, agenda, cobros, expediente, sistema) for c in vars(m).values()
        if isinstance(c, type) and issubclass(c, Salida) and c.__name__.endswith("Leer")
    ]  # fmt: skip
    modelos = {m.class_.__name__: m.class_ for m in Base.registry.mappers}
    vistos, ocultos = set(), []
    for clase in clases:
        nombre = clase.__name__.removesuffix("Leer")
        modelo = modelos[otro_nombre.get(nombre, nombre)]
        vistos.add(modelo.__name__)
        ocultos += [
            f"{clase.__name__}.{campo}" for campo, info in clase.model_fields.items()
            if not hasattr(modelo, campo) and not info.is_required()
        ]  # fmt: skip
    assert not ocultos
    assert vistos >= {
        "Consultorio", "Usuario", "Solicitud", "Paciente", "Cita", "Consulta", "Adenda", "Receta",
        "Caso", "Tramite", "TramiteHistorial", "Documento", "LigaDocumentos", "PerfilFiscal",
        "Factura", "Cargo", "LineaCargo", "Pago", "NotaInterna", "Pendiente", "Bitacora",
        "SolicitudIA",
    }  # fmt: skip


def test_las_lecturas_traen_lo_que_pide_la_especificacion():
    """IDEA.md §6 y los §Contracts de las specs 002 y 003."""
    from app.schemas import acceso, agenda, cobros, expediente, sistema

    pedidos = {
        agenda.PacienteLeer: {"alergias", "polizas", "perfiles_fiscales"},
        cobros.CargoLeer: {
            "lineas",
            "aplicaciones",
            "total_centavos",
            "saldo_centavos",
            "por_responsable",
        },
        cobros.FacturaLeer: {"uuid_fiscal", "total_centavos", "xml_archivo_id", "pdf_archivo_id"},
        expediente.ConsultaLeer: {"signos_vitales", "adendas"},
        expediente.AdendaLeer: {"autor_id", "texto", "creada_en"},
        cobros.CorteLeer: {"fondo_centavos", "movimientos", "formas"},
        cobros.PagoLeer: {
            "forma",
            "monto_centavos",
            "comprobante_documento_id",
            "recibido_en",
            "recibido_por",
        },
        cobros.TramiteLeer: {"historial"},
        cobros.TramiteHistorialLeer: {"de", "a", "por", "en"},
        acceso.LigaLeer: {"paciente_id", "expira_en", "revocada_en"},
        sistema.BitacoraLeer: {"usuario_id", "accion", "creada_en"},
        sistema.SolicitudIALeer: {"funcion", "sugerencia", "resultado"},
    }
    for clase, campos in pedidos.items():
        assert campos <= set(clase.model_fields), clase.__name__
    assert not {"token", "token_hash"} & set(acceso.LigaLeer.model_fields)
    # Un día sin cerrar también se consulta: K10 de la spec 003.
    abierto = cobros.CorteLeer(
        fecha="2027-03-01", fondo_centavos=0, movimientos=[],
        formas=[{"forma": "efectivo", "esperado_centavos": 0}],
    )  # fmt: skip
    assert abierto.cerrado_en is None
    assert abierto.formas[0].contado_centavos is None

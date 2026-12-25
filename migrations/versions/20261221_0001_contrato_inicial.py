"""contrato inicial

Revision ID: 0001
Revises:
Create Date: 2026-12-21 12:46:09.036479
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Seguridad a nivel base de datos (ADR 0003). La escribe una persona, no el autogenerado.
ROLES = ("quirox_owner", "quirox_app", "quirox_auth")
SIN_RLS = ("intentos_login",)
SOLO_AGREGAR = (
    "intentos_login", "cargos", "lineas_cargo", "pagos", "aplicaciones", "llaves_idempotencia",
    "cajas_aperturas", "cortes", "cortes_formas", "tramite_historial", "bitacora", "eventos",
    "adendas", "avisos_privacidad", "consentimientos", "receta_medicamentos", "recetas", "solicitudes_ia",
)  # fmt: skip
MUTABLES = (
    "usuarios", "sesiones", "invitaciones", "ligas_documentos", "sedes", "solicitudes",
    "pacientes", "polizas", "perfiles_fiscales", "citas", "casos", "consultas", "recetas_frecuentes", "archivos", "documentos", "audios_dictado", "facturas", "notas_internas", "pendientes", "contadores", "tramites",
)  # fmt: skip
# Las pone la base: la aplicación no puede fecharlas ni ordenarlas a mano.
DEL_SERVIDOR = (
    "secuencia", "creado_en", "creada_en", "recibido_en", "cerrado_en", "abierta_en", "en",
    "registrado_en", "vigente_desde", "emitida_en",
)  # fmt: skip
CONTEXTO = "NULLIF(current_setting('app.consultorio_id', true), '')::uuid"

FUNCIONES = {
    "rechazar_cambio": """
        BEGIN
            RAISE EXCEPTION '% es de solo agregar', TG_TABLE_NAME USING ERRCODE = '23001';
        END
    """,
    "proteger_nota_firmada": """
        BEGIN
            IF OLD.estado = 'firmada' THEN
                RAISE EXCEPTION 'una nota firmada solo recibe adendas' USING ERRCODE = '23001';
            END IF;
            RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
        END
    """,
    "exigir_nota_firmada": """
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM consultas WHERE id = NEW.consulta_id AND estado = 'firmada'
            ) THEN
                RAISE EXCEPTION 'la adenda exige una nota firmada' USING ERRCODE = '23001';
            END IF;
            RETURN NEW;
        END
    """,
    # Única excepción: ligar una vez el paciente a un consentimiento de una solicitud (P2c).
    "proteger_consentimiento": """
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.paciente_id IS NULL AND NEW.paciente_id IS NOT NULL
               AND to_jsonb(NEW) - 'paciente_id' = to_jsonb(OLD) - 'paciente_id' THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'consentimientos es de solo agregar' USING ERRCODE = '23001';
        END
    """,
    # La propuesta no cambia; el resultado se completa una sola vez (spec 002).
    "proteger_propuesta_ia": """
        DECLARE
            resultado_cols text[] := ARRAY[
                'resultado', 'resultado_por_campo', 'resuelta_en', 'resuelta_por',
                'cerrada_por_solicitud_id'
            ];
            columna text;
        BEGIN
            IF TG_OP = 'UPDATE' AND to_jsonb(NEW) - resultado_cols = to_jsonb(OLD) - resultado_cols
            THEN
                FOREACH columna IN ARRAY resultado_cols LOOP
                    IF to_jsonb(OLD) -> columna <> 'null'::jsonb
                       AND to_jsonb(NEW) -> columna IS DISTINCT FROM to_jsonb(OLD) -> columna THEN
                        RAISE EXCEPTION 'la propuesta ya fue resuelta' USING ERRCODE = '23001';
                    END IF;
                END LOOP;
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'solicitudes_ia es de solo agregar' USING ERRCODE = '23001';
        END
    """,
    # Una receta emitida solo se puede cancelar, con fecha y motivo.
    "proteger_receta": """
        DECLARE
            cancelacion text[] := ARRAY['estado', 'cancelada_en', 'motivo_cancelacion'];
        BEGIN
            IF TG_OP = 'UPDATE' AND OLD.estado = 'emitida' AND NEW.estado = 'cancelada'
               AND NEW.cancelada_en IS NOT NULL AND btrim(NEW.motivo_cancelacion) <> ''
               AND to_jsonb(NEW) - cancelacion = to_jsonb(OLD) - cancelacion THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'una receta emitida solo se cancela' USING ERRCODE = '23001';
        END
    """,
    # Los renglones entran en la misma transacción que su encabezado o ya no entran. `now()` es la
    # hora de inicio de la transacción (también dentro de un savepoint) y la aplicación no puede
    # escribir `emitida_en` ni `cerrado_en`.
    "exigir_receta_en_emision": """
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM recetas
                WHERE id = NEW.receta_id AND estado = 'emitida' AND emitida_en = now()
            ) THEN
                RAISE EXCEPTION 'una receta emitida no admite más medicamentos'
                    USING ERRCODE = '23001';
            END IF;
            RETURN NEW;
        END
    """,
    "exigir_corte_en_cierre": """
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM cortes WHERE id = NEW.corte_id AND cerrado_en = now()
            ) THEN
                RAISE EXCEPTION 'un corte cerrado no se modifica' USING ERRCODE = '23001';
            END IF;
            RETURN NEW;
        END
    """,
}
DISPARADORES = (
    ("recetas", "BEFORE UPDATE OR DELETE", "proteger_receta"),
    ("receta_medicamentos", "BEFORE INSERT", "exigir_receta_en_emision"),
    ("receta_medicamentos", "BEFORE UPDATE OR DELETE", "rechazar_cambio"),
    ("cortes_formas", "BEFORE INSERT", "exigir_corte_en_cierre"),
    ("consultas", "BEFORE UPDATE OR DELETE", "proteger_nota_firmada"),
    ("adendas", "BEFORE INSERT", "exigir_nota_firmada"),
    ("adendas", "BEFORE UPDATE OR DELETE", "rechazar_cambio"),
    ("avisos_privacidad", "BEFORE UPDATE OR DELETE", "rechazar_cambio"),
    ("consentimientos", "BEFORE UPDATE OR DELETE", "proteger_consentimiento"),
    ("bitacora", "BEFORE UPDATE OR DELETE", "rechazar_cambio"),
    ("solicitudes_ia", "BEFORE UPDATE OR DELETE", "proteger_propuesta_ia"),
)


def crear_roles() -> None:
    # Los roles son del clúster: se crean sin contraseña ni LOGIN y nunca se borran.
    for rol in ROLES:
        op.execute(
            f"""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{rol}') THEN
                    CREATE ROLE {rol} NOLOGIN;
                END IF;
            END $$
            """
        )


def asegurar() -> None:
    for nombre, cuerpo in FUNCIONES.items():
        op.execute(
            f"CREATE FUNCTION {nombre}() RETURNS trigger LANGUAGE plpgsql "
            f"SET search_path = pg_catalog, public, pg_temp AS $f${cuerpo}$f$"
        )
    for tabla, momento, funcion in DISPARADORES:
        op.execute(
            f"CREATE TRIGGER {funcion} {momento} ON {tabla} "
            f"FOR EACH ROW EXECUTE FUNCTION {funcion}()"
        )
    for tabla in ("consultorios", *SOLO_AGREGAR, *MUTABLES):
        if tabla in SIN_RLS:
            continue
        columna = "id" if tabla == "consultorios" else "consultorio_id"
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY por_consultorio ON {tabla} "
            f"USING ({columna} = {CONTEXTO}) WITH CHECK ({columna} = {CONTEXTO})"
        )
    op.execute("GRANT USAGE ON SCHEMA public TO quirox_app, quirox_auth")
    op.execute("GRANT SELECT, UPDATE ON consultorios TO quirox_app")
    op.execute(f"GRANT SELECT ON {', '.join(SOLO_AGREGAR)} TO quirox_app")
    for tabla in SOLO_AGREGAR:
        # `intentos_login` conserva `creado_en` para que el límite se pruebe con un reloj falso.
        vetadas = () if tabla in SIN_RLS else DEL_SERVIDOR
        if tabla == "recetas":  # nace emitida; cancelar pasa por `proteger_receta`
            vetadas = (*vetadas, "estado", "cancelada_en", "motivo_cancelacion")
        lista = ", ".join(f"'{c}'" for c in vetadas) or "''"
        op.execute(
            f"""
            DO $$ BEGIN
                EXECUTE format('GRANT INSERT (%s) ON {tabla} TO quirox_app', (
                    SELECT string_agg(quote_ident(column_name), ', ')
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = '{tabla}'
                      AND column_name NOT IN ({lista})
                ));
            END $$
            """
        )
    op.execute(f"GRANT SELECT, INSERT ON {', '.join(MUTABLES)} TO quirox_app")
    completas = [t for t in MUTABLES if t != "archivos"]
    op.execute(f"GRANT UPDATE ON {', '.join(completas)} TO quirox_app")
    # El hash y la clave de un archivo recibido no se reescriben.
    op.execute("GRANT UPDATE (escaneo, escaneado_en, borrado_en) ON archivos TO quirox_app")
    op.execute("GRANT UPDATE (estado, cancelada_en, motivo_cancelacion) ON recetas TO quirox_app")
    op.execute("GRANT UPDATE (paciente_id) ON consentimientos TO quirox_app")
    op.execute("GRANT DELETE ON recetas_frecuentes TO quirox_app")
    op.execute(
        "GRANT UPDATE (resultado, resultado_por_campo, resuelta_en, resuelta_por, "
        "cerrada_por_solicitud_id) ON solicitudes_ia TO quirox_app"
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    crear_roles()
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table(
        "consultorios",
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("domicilio", sa.Text(), nullable=True),
        sa.Column("ia_habilitada", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consultorios")),
        sa.UniqueConstraint("slug", name=op.f("uq_consultorios_slug")),
    )
    op.create_table(
        "intentos_login",
        sa.Column("correo_hash", sa.Text(), nullable=False),
        sa.Column("ip", sa.Text(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_intentos_login")),
    )
    op.create_index(
        op.f("ix_intentos_login_correo_hash_creado_en"),
        "intentos_login",
        ["correo_hash", "creado_en"],
        unique=False,
    )
    op.create_index(
        op.f("ix_intentos_login_ip_creado_en"), "intentos_login", ["ip", "creado_en"], unique=False
    )
    op.create_table(
        "archivos",
        sa.Column("clave_almacen", sa.Text(), nullable=False),
        sa.Column("tamano_bytes", sa.BigInteger(), nullable=False),
        sa.Column("tipo_detectado", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("nombre_original", sa.Text(), nullable=True),
        sa.Column("escaneo", sa.Text(), server_default="pendiente", nullable=False),
        sa.Column("escaneado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("borrado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "escaneo IN ('pendiente', 'limpio', 'infectado')", name=op.f("ck_archivos_escaneo")
        ),
        sa.CheckConstraint("tamano_bytes >= 0", name=op.f("ck_archivos_tamano")),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_archivos_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_archivos")),
        sa.UniqueConstraint("clave_almacen", name=op.f("uq_archivos_clave_almacen")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_archivos_consultorio_id_id")),
    )
    op.create_table(
        "avisos_privacidad",
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("finalidades", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "vigente_desde",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_avisos_privacidad_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_avisos_privacidad")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_avisos_privacidad_consultorio_id_id")
        ),
        sa.UniqueConstraint(
            "consultorio_id", "version", name=op.f("uq_avisos_privacidad_consultorio_id_version")
        ),
    )
    op.create_table(
        "contadores",
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("valor", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_contadores_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contadores")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_contadores_consultorio_id_id")),
        sa.UniqueConstraint(
            "consultorio_id", "nombre", name=op.f("uq_contadores_consultorio_id_nombre")
        ),
    )
    op.create_table(
        "eventos",
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("datos", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_eventos_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eventos")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_eventos_consultorio_id_id")),
    )
    op.create_table(
        "pacientes",
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("nacimiento", sa.Date(), nullable=True),
        sa.Column("telefono", sa.Text(), nullable=True),
        sa.Column(
            "alergias", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("antecedentes", sa.Text(), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_pacientes_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pacientes")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_pacientes_consultorio_id_id")),
    )
    op.create_table(
        "sedes",
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("domicilio", sa.Text(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_sedes_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sedes")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_sedes_consultorio_id_id")),
    )
    op.create_table(
        "usuarios",
        sa.Column("correo", sa.Text(), nullable=False),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("contrasena_hash", sa.Text(), nullable=False),
        sa.Column("rol", sa.Text(), nullable=False),
        sa.Column("activo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("cedula", sa.Text(), nullable=True),
        sa.Column("institucion_titulo", sa.Text(), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("rol IN ('medico', 'asistente')", name=op.f("ck_usuarios_rol")),
        sa.CheckConstraint("correo = lower(correo)", name=op.f("ck_usuarios_correo_minusculas")),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_usuarios_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usuarios")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_usuarios_consultorio_id_id")),
        sa.UniqueConstraint("correo", name=op.f("uq_usuarios_correo")),
    )
    op.create_table(
        "bitacora",
        sa.Column("usuario_id", sa.Uuid(), nullable=True),
        sa.Column("accion", sa.Text(), nullable=False),
        sa.Column("recurso_tipo", sa.Text(), nullable=True),
        sa.Column("recurso_id", sa.Uuid(), nullable=True),
        sa.Column(
            "datos",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "usuario_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_bitacora_usuario_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_bitacora_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bitacora")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_bitacora_consultorio_id_id")),
    )
    op.create_table(
        "cajas_aperturas",
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("fondo_centavos", sa.BigInteger(), nullable=False),
        sa.Column("abierta_por", sa.Uuid(), nullable=False),
        sa.Column(
            "abierta_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("fondo_centavos >= 0", name=op.f("ck_cajas_aperturas_fondo")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "abierta_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_cajas_aperturas_abierta_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_cajas_aperturas_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cajas_aperturas")),
        sa.UniqueConstraint(
            "consultorio_id", "fecha", name=op.f("uq_cajas_aperturas_consultorio_id_fecha")
        ),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_cajas_aperturas_consultorio_id_id")
        ),
    )
    op.create_table(
        "cargos",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("origen_tipo", sa.Text(), nullable=False),
        sa.Column("origen_id", sa.Uuid(), nullable=False),
        sa.Column("creado_por", sa.Uuid(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "origen_tipo IN ('consulta', 'cirugia')", name=op.f("ck_cargos_origen_tipo")
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "creado_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_cargos_creado_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_cargos_paciente_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_cargos_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cargos")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_cargos_consultorio_id_id")),
    )
    op.create_table(
        "casos",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("medico_id", sa.Uuid(), nullable=False),
        sa.Column("procedimiento", sa.Text(), nullable=False),
        sa.Column("hospital", sa.Text(), nullable=True),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "equipo", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("origen", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="programado", nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "estado IN ('programado', 'realizado', 'cancelado')", name=op.f("ck_casos_estado")
        ),
        sa.CheckConstraint("origen IN ('programada', 'urgencia')", name=op.f("ck_casos_origen")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "medico_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_casos_medico_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_casos_paciente_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_casos_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_casos")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_casos_consultorio_id_id")),
    )
    op.create_table(
        "cortes",
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cerrado_por", sa.Uuid(), nullable=False),
        sa.Column(
            "cerrado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "cerrado_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_cortes_cerrado_por"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_cortes_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cortes")),
        sa.UniqueConstraint("consultorio_id", "fecha", name=op.f("uq_cortes_consultorio_id_fecha")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_cortes_consultorio_id_id")),
    )
    op.create_table(
        "invitaciones",
        sa.Column("creada_por", sa.Uuid(), nullable=False),
        sa.Column("correo", sa.Text(), nullable=False),
        sa.Column("rol", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("rol IN ('medico', 'asistente')", name=op.f("ck_invitaciones_rol")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "creada_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_invitaciones_creada_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_invitaciones_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitaciones")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_invitaciones_consultorio_id_id")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invitaciones_token_hash")),
    )
    op.create_table(
        "ligas_documentos",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("creada_por", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archivos_recibidos", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "creada_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_ligas_documentos_creada_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_ligas_documentos_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_ligas_documentos_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ligas_documentos")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_ligas_documentos_consultorio_id_id")
        ),
        sa.UniqueConstraint("token_hash", name=op.f("uq_ligas_documentos_token_hash")),
    )
    op.create_table(
        "llaves_idempotencia",
        sa.Column("llave", sa.Text(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("operacion", sa.Text(), nullable=False),
        sa.Column("huella", sa.Text(), nullable=False),
        sa.Column("recurso_id", sa.Uuid(), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "usuario_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_llaves_idempotencia_usuario_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_llaves_idempotencia_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llaves_idempotencia")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_llaves_idempotencia_consultorio_id_id")
        ),
        sa.UniqueConstraint(
            "consultorio_id", "llave", name=op.f("uq_llaves_idempotencia_consultorio_id_llave")
        ),
    )
    op.create_table(
        "notas_internas",
        sa.Column("autor_id", sa.Uuid(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column(
            "menciones", postgresql.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("recurso_tipo", sa.Text(), nullable=True),
        sa.Column("recurso_id", sa.Uuid(), nullable=True),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "autor_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_notas_internas_autor_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_notas_internas_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notas_internas")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_notas_internas_consultorio_id_id")
        ),
    )
    op.create_table(
        "polizas",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("aseguradora", sa.Text(), nullable=False),
        sa.Column("numero", sa.Text(), nullable=False),
        sa.Column("vigencia_fin", sa.Date(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_polizas_paciente_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_polizas_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_polizas")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_polizas_consultorio_id_id")),
    )
    op.create_table(
        "recetas_frecuentes",
        sa.Column("medico_id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("medicamentos", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "medico_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_recetas_frecuentes_medico_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_recetas_frecuentes_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recetas_frecuentes")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_recetas_frecuentes_consultorio_id_id")
        ),
        sa.UniqueConstraint(
            "consultorio_id",
            "medico_id",
            "nombre",
            name=op.f("uq_recetas_frecuentes_consultorio_id_medico_id_nombre"),
        ),
    )
    op.create_table(
        "sesiones",
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "usada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "usuario_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_sesiones_usuario_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_sesiones_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sesiones")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_sesiones_consultorio_id_id")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sesiones_token_hash")),
    )
    op.create_table(
        "solicitudes",
        sa.Column("folio", sa.Text(), nullable=False),
        sa.Column("nombre", sa.Text(), nullable=False),
        sa.Column("telefono", sa.Text(), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("aseguradora", sa.Text(), nullable=True),
        sa.Column("estado", sa.Text(), server_default="nueva", nullable=False),
        sa.Column("paciente_id", sa.Uuid(), nullable=True),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "estado IN ('nueva', 'convertida', 'descartada')", name=op.f("ck_solicitudes_estado")
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_solicitudes_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_solicitudes_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_solicitudes")),
        sa.UniqueConstraint(
            "consultorio_id", "folio", name=op.f("uq_solicitudes_consultorio_id_folio")
        ),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_solicitudes_consultorio_id_id")),
    )
    op.create_table(
        "solicitudes_ia",
        sa.Column("funcion", sa.Text(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("recurso_tipo", sa.Text(), nullable=False),
        sa.Column("recurso_id", sa.Uuid(), nullable=False),
        sa.Column("proveedor", sa.Text(), nullable=False),
        sa.Column("modelo", sa.Text(), nullable=False),
        sa.Column("version_instrucciones", sa.Text(), nullable=False),
        sa.Column("estado_tecnico", sa.Text(), nullable=False),
        sa.Column("entrada_sha256", sa.Text(), nullable=False),
        sa.Column("transcripcion", sa.Text(), nullable=True),
        sa.Column("sugerencia", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("resultado", sa.Text(), nullable=True),
        sa.Column("resultado_por_campo", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("resuelta_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resuelta_por", sa.Uuid(), nullable=True),
        sa.Column("cerrada_por_solicitud_id", sa.Uuid(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "estado_tecnico IN ('ok', 'invalida', 'fallo_proveedor')",
            name=op.f("ck_solicitudes_ia_estado_tecnico"),
        ),
        sa.CheckConstraint(
            "funcion IN ('dictado_nota', 'extraccion_documento')",
            name=op.f("ck_solicitudes_ia_funcion"),
        ),
        sa.CheckConstraint(
            "resultado IN ('aceptada', 'editada', 'descartada')",
            name=op.f("ck_solicitudes_ia_resultado"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "cerrada_por_solicitud_id"],
            ["solicitudes_ia.consultorio_id", "solicitudes_ia.id"],
            name=op.f("fk_solicitudes_ia_cerrada_por_solicitud_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "resuelta_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_solicitudes_ia_resuelta_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "usuario_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_solicitudes_ia_usuario_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_solicitudes_ia_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_solicitudes_ia")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_solicitudes_ia_consultorio_id_id")
        ),
    )
    op.create_table(
        "citas",
        sa.Column("medico_id", sa.Uuid(), nullable=False),
        sa.Column("sede_id", sa.Uuid(), nullable=False),
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("solicitud_id", sa.Uuid(), nullable=True),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="por_confirmar", nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        postgresql.ExcludeConstraint(
            (sa.column("consultorio_id"), "="),
            (sa.column("medico_id"), "="),
            (sa.text("tstzrange(inicio, fin, '[)')"), "&&"),
            where=sa.text("estado <> 'cancelada'"),
            using="gist",
            name="ex_citas_sin_empalmes",
        ),
        sa.CheckConstraint(
            "estado IN ('por_confirmar', 'confirmada', 'atendida', 'cancelada')",
            name=op.f("ck_citas_estado"),
        ),
        sa.CheckConstraint("fin > inicio", name=op.f("ck_citas_intervalo")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "medico_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_citas_medico_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_citas_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "sede_id"],
            ["sedes.consultorio_id", "sedes.id"],
            name=op.f("fk_citas_sede_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "solicitud_id"],
            ["solicitudes.consultorio_id", "solicitudes.id"],
            name=op.f("fk_citas_solicitud_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_citas_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_citas")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_citas_consultorio_id_id")),
    )
    op.create_table(
        "cortes_formas",
        sa.Column("corte_id", sa.Uuid(), nullable=False),
        sa.Column("forma", sa.Text(), nullable=False),
        sa.Column("esperado_centavos", sa.BigInteger(), nullable=False),
        sa.Column("contado_centavos", sa.BigInteger(), nullable=False),
        sa.Column("diferencia_centavos", sa.BigInteger(), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "forma IN ('efectivo', 'tarjeta', 'transferencia', 'cheque')",
            name=op.f("ck_cortes_formas_forma"),
        ),
        sa.CheckConstraint("contado_centavos >= 0", name=op.f("ck_cortes_formas_contado")),
        sa.CheckConstraint(
            "diferencia_centavos = contado_centavos - esperado_centavos",
            name=op.f("ck_cortes_formas_diferencia"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "corte_id"],
            ["cortes.consultorio_id", "cortes.id"],
            name=op.f("fk_cortes_formas_corte_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_cortes_formas_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cortes_formas")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_cortes_formas_consultorio_id_id")
        ),
        sa.UniqueConstraint(
            "consultorio_id",
            "corte_id",
            "forma",
            name=op.f("uq_cortes_formas_consultorio_id_corte_id_forma"),
        ),
    )
    op.create_table(
        "documentos",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("archivo_id", sa.Uuid(), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("direccion", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="por revisar", nullable=False),
        sa.Column("canal", sa.Text(), nullable=False),
        sa.Column("liga_id", sa.Uuid(), nullable=True),
        sa.Column("revisado_por", sa.Uuid(), nullable=True),
        sa.Column("revisado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_rechazo", sa.Text(), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("canal IN ('liga', 'consultorio')", name=op.f("ck_documentos_canal")),
        sa.CheckConstraint(
            "direccion IN ('enviado', 'recibido')", name=op.f("ck_documentos_direccion")
        ),
        sa.CheckConstraint(
            "estado IN ('por revisar', 'confirmado', 'rechazado')",
            name=op.f("ck_documentos_estado"),
        ),
        sa.CheckConstraint(
            "tipo IN ('poliza', 'constancia_fiscal', 'identificacion', 'estudio', 'consentimiento', 'otro')",
            name=op.f("ck_documentos_tipo"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "archivo_id"],
            ["archivos.consultorio_id", "archivos.id"],
            name=op.f("fk_documentos_archivo_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "liga_id"],
            ["ligas_documentos.consultorio_id", "ligas_documentos.id"],
            name=op.f("fk_documentos_liga_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_documentos_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "revisado_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_documentos_revisado_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_documentos_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documentos")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_documentos_consultorio_id_id")),
    )
    op.create_table(
        "facturas",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("cargo_id", sa.Uuid(), nullable=True),
        sa.Column("uuid_fiscal", sa.Uuid(), nullable=False),
        sa.Column("total_centavos", sa.BigInteger(), nullable=False),
        sa.Column("forma_pago", sa.Text(), nullable=False),
        sa.Column("rfc_receptor", sa.Text(), nullable=False),
        sa.Column("xml_archivo_id", sa.Uuid(), nullable=False),
        sa.Column("pdf_archivo_id", sa.Uuid(), nullable=True),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("total_centavos >= 0", name=op.f("ck_facturas_total")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "cargo_id"],
            ["cargos.consultorio_id", "cargos.id"],
            name=op.f("fk_facturas_cargo_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_facturas_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "pdf_archivo_id"],
            ["archivos.consultorio_id", "archivos.id"],
            name=op.f("fk_facturas_pdf_archivo_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "xml_archivo_id"],
            ["archivos.consultorio_id", "archivos.id"],
            name=op.f("fk_facturas_xml_archivo_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_facturas_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_facturas")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_facturas_consultorio_id_id")),
        sa.UniqueConstraint(
            "consultorio_id", "uuid_fiscal", name=op.f("uq_facturas_consultorio_id_uuid_fiscal")
        ),
    )
    op.create_table(
        "lineas_cargo",
        sa.Column("cargo_id", sa.Uuid(), nullable=False),
        sa.Column("posicion", sa.Integer(), nullable=False),
        sa.Column("concepto", sa.Text(), nullable=False),
        sa.Column("descripcion_interna", sa.Text(), nullable=True),
        sa.Column("cantidad", sa.Integer(), nullable=False),
        sa.Column("precio_centavos", sa.BigInteger(), nullable=False),
        sa.Column("responsable", sa.Text(), nullable=False),
        sa.Column("componente", sa.Text(), nullable=True),
        sa.Column("revierte_id", sa.Uuid(), nullable=True),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("creada_por", sa.Uuid(), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "componente IN ('aseguradora', 'deducible', 'coaseguro', 'no_cubierto')",
            name=op.f("ck_lineas_cargo_componente"),
        ),
        sa.CheckConstraint(
            "responsable IN ('paciente', 'aseguradora')", name=op.f("ck_lineas_cargo_responsable")
        ),
        sa.CheckConstraint(
            "(revierte_id IS NULL AND cantidad > 0) OR (revierte_id IS NOT NULL AND cantidad < 0 AND motivo IS NOT NULL)",
            name=op.f("ck_lineas_cargo_signo"),
        ),
        sa.CheckConstraint("precio_centavos >= 0", name=op.f("ck_lineas_cargo_precio")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "cargo_id"],
            ["cargos.consultorio_id", "cargos.id"],
            name=op.f("fk_lineas_cargo_cargo_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "creada_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_lineas_cargo_creada_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "revierte_id"],
            ["lineas_cargo.consultorio_id", "lineas_cargo.id"],
            name=op.f("fk_lineas_cargo_revierte_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_lineas_cargo_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lineas_cargo")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_lineas_cargo_consultorio_id_id")),
        sa.UniqueConstraint(
            "consultorio_id", "revierte_id", name=op.f("uq_lineas_cargo_consultorio_id_revierte_id")
        ),
    )
    op.create_table(
        "pendientes",
        sa.Column("asignado_a", sa.Uuid(), nullable=True),
        sa.Column("paciente_id", sa.Uuid(), nullable=True),
        sa.Column("caso_id", sa.Uuid(), nullable=True),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("origen", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="abierto", nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "estado IN ('abierto', 'hecho', 'cancelado')", name=op.f("ck_pendientes_estado")
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "asignado_a"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_pendientes_asignado_a"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "caso_id"],
            ["casos.consultorio_id", "casos.id"],
            name=op.f("fk_pendientes_caso_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_pendientes_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_pendientes_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pendientes")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_pendientes_consultorio_id_id")),
    )
    op.create_table(
        "tramites",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("caso_id", sa.Uuid(), nullable=False),
        sa.Column("aseguradora", sa.Text(), nullable=False),
        sa.Column("modalidad", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="borrador", nullable=False),
        sa.Column(
            "estado_desde",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("folio", sa.Text(), nullable=True),
        sa.Column("cargo_id", sa.Uuid(), nullable=True),
        sa.Column("autorizado_centavos", sa.BigInteger(), nullable=True),
        sa.Column("deducible_centavos", sa.BigInteger(), nullable=True),
        sa.Column("coaseguro_modo", sa.Text(), nullable=True),
        sa.Column("coaseguro_pb", sa.Integer(), nullable=True),
        sa.Column("coaseguro_tope_centavos", sa.BigInteger(), nullable=True),
        sa.Column("coaseguro_centavos", sa.BigInteger(), nullable=True),
        sa.Column("aseguradora_paga_centavos", sa.BigInteger(), nullable=True),
        sa.Column("paciente_paga_centavos", sa.BigInteger(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "coaseguro_modo IN ('monto', 'pb')", name=op.f("ck_tramites_coaseguro_modo")
        ),
        sa.CheckConstraint(
            "estado IN ('borrador', 'documentos_pendientes', 'enviado', 'en_revision', 'autorizado', 'rechazado', 'pagado', 'cerrado')",
            name=op.f("ck_tramites_estado"),
        ),
        sa.CheckConstraint(
            "modalidad IN ('pago_directo', 'programacion', 'reembolso')",
            name=op.f("ck_tramites_modalidad"),
        ),
        sa.CheckConstraint(
            "coaseguro_pb BETWEEN 0 AND 10000", name=op.f("ck_tramites_coaseguro_pb_rango")
        ),
        sa.CheckConstraint(
            "autorizado_centavos >= 0 AND deducible_centavos >= 0 AND coaseguro_tope_centavos >= 0 AND coaseguro_centavos >= 0 AND aseguradora_paga_centavos >= 0 AND paciente_paga_centavos >= 0",
            name=op.f("ck_tramites_montos"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "cargo_id"],
            ["cargos.consultorio_id", "cargos.id"],
            name=op.f("fk_tramites_cargo_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "caso_id"],
            ["casos.consultorio_id", "casos.id"],
            name=op.f("fk_tramites_caso_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_tramites_paciente_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_tramites_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tramites")),
        sa.UniqueConstraint(
            "consultorio_id", "cargo_id", name=op.f("uq_tramites_consultorio_id_cargo_id")
        ),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_tramites_consultorio_id_id")),
    )
    op.create_table(
        "consentimientos",
        sa.Column("secuencia", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("paciente_id", sa.Uuid(), nullable=True),
        sa.Column("solicitud_id", sa.Uuid(), nullable=True),
        sa.Column("aviso_id", sa.Uuid(), nullable=True),
        sa.Column("decisiones", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("medio", sa.Text(), nullable=False),
        sa.Column("liga_id", sa.Uuid(), nullable=True),
        sa.Column("evidencia_documento_id", sa.Uuid(), nullable=True),
        sa.Column(
            "registrado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("registrado_por", sa.Uuid(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "medio IN ('formulario', 'liga', 'presencial')", name=op.f("ck_consentimientos_medio")
        ),
        sa.CheckConstraint(
            "tipo = 'revocacion' OR aviso_id IS NOT NULL", name=op.f("ck_consentimientos_aviso")
        ),
        sa.CheckConstraint(
            "tipo IN ('otorgamiento', 'revocacion')", name=op.f("ck_consentimientos_tipo")
        ),
        sa.CheckConstraint(
            "paciente_id IS NOT NULL OR solicitud_id IS NOT NULL",
            name=op.f("ck_consentimientos_titular"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "aviso_id"],
            ["avisos_privacidad.consultorio_id", "avisos_privacidad.id"],
            name=op.f("fk_consentimientos_aviso_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "evidencia_documento_id"],
            ["documentos.consultorio_id", "documentos.id"],
            name=op.f("fk_consentimientos_evidencia_documento_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "liga_id"],
            ["ligas_documentos.consultorio_id", "ligas_documentos.id"],
            name=op.f("fk_consentimientos_liga_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_consentimientos_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "registrado_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_consentimientos_registrado_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "solicitud_id"],
            ["solicitudes.consultorio_id", "solicitudes.id"],
            name=op.f("fk_consentimientos_solicitud_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_consentimientos_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consentimientos")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_consentimientos_consultorio_id_id")
        ),
        sa.UniqueConstraint(
            "consultorio_id", "liga_id", name=op.f("uq_consentimientos_consultorio_id_liga_id")
        ),
    )
    op.create_table(
        "consultas",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("medico_id", sa.Uuid(), nullable=False),
        sa.Column("cita_id", sa.Uuid(), nullable=True),
        sa.Column("estado", sa.Text(), server_default="borrador", nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("ta_sistolica", sa.SmallInteger(), nullable=True),
        sa.Column("ta_diastolica", sa.SmallInteger(), nullable=True),
        sa.Column("fc", sa.SmallInteger(), nullable=True),
        sa.Column("fr", sa.SmallInteger(), nullable=True),
        sa.Column("temperatura", sa.Numeric(precision=4, scale=1), nullable=True),
        sa.Column("spo2", sa.SmallInteger(), nullable=True),
        sa.Column("peso_kg", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("talla_cm", sa.Numeric(precision=5, scale=1), nullable=True),
        sa.Column("imc", sa.Numeric(precision=5, scale=1), nullable=True),
        sa.Column("observaciones", sa.Text(), nullable=True),
        sa.Column("exploracion", sa.Text(), nullable=True),
        sa.Column(
            "diagnosticos",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("plan", sa.Text(), nullable=True),
        sa.Column("firmada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("firmada_por", sa.Uuid(), nullable=True),
        sa.Column("huella_sha256", sa.Text(), nullable=True),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "(estado = 'firmada') = (firmada_en IS NOT NULL) AND (estado = 'firmada') = (firmada_por IS NOT NULL) AND (estado = 'firmada') = (huella_sha256 IS NOT NULL)",
            name=op.f("ck_consultas_firma_completa"),
        ),
        sa.CheckConstraint(
            "estado IN ('borrador', 'firmada', 'descartada')", name=op.f("ck_consultas_estado")
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "cita_id"],
            ["citas.consultorio_id", "citas.id"],
            name=op.f("fk_consultas_cita_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "firmada_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_consultas_firmada_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "medico_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_consultas_medico_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_consultas_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_consultas_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consultas")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_consultas_consultorio_id_id")),
    )
    op.create_table(
        "pagos",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("pagador", sa.Text(), nullable=False),
        sa.Column("forma", sa.Text(), nullable=False),
        sa.Column("monto_centavos", sa.BigInteger(), nullable=False),
        sa.Column("referencia", sa.Text(), nullable=True),
        sa.Column("referencia_norm", sa.Text(), nullable=True),
        sa.Column("comprobante_documento_id", sa.Uuid(), nullable=True),
        sa.Column("fecha_caja", sa.Date(), nullable=False),
        sa.Column("recibido_por", sa.Uuid(), nullable=False),
        sa.Column(
            "recibido_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revierte_id", sa.Uuid(), nullable=True),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "forma IN ('efectivo', 'tarjeta', 'transferencia', 'cheque')",
            name=op.f("ck_pagos_forma"),
        ),
        sa.CheckConstraint("pagador IN ('paciente', 'aseguradora')", name=op.f("ck_pagos_pagador")),
        sa.CheckConstraint(
            "(revierte_id IS NULL AND monto_centavos > 0) OR (revierte_id IS NOT NULL AND monto_centavos < 0 AND motivo IS NOT NULL)",
            name=op.f("ck_pagos_signo"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "comprobante_documento_id"],
            ["documentos.consultorio_id", "documentos.id"],
            name=op.f("fk_pagos_comprobante_documento_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_pagos_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "recibido_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_pagos_recibido_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "revierte_id"],
            ["pagos.consultorio_id", "pagos.id"],
            name=op.f("fk_pagos_revierte_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_pagos_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pagos")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_pagos_consultorio_id_id")),
        sa.UniqueConstraint(
            "consultorio_id", "revierte_id", name=op.f("uq_pagos_consultorio_id_revierte_id")
        ),
    )
    op.create_index(
        op.f("ix_pagos_consultorio_id_fecha_caja_forma"),
        "pagos",
        ["consultorio_id", "fecha_caja", "forma"],
        unique=False,
    )
    op.create_index(
        op.f("ix_pagos_consultorio_id_paciente_id_forma_referencia_norm"),
        "pagos",
        ["consultorio_id", "paciente_id", "forma", "referencia_norm"],
        unique=False,
    )
    op.create_table(
        "perfiles_fiscales",
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("rfc", sa.Text(), nullable=False),
        sa.Column("razon_social", sa.Text(), nullable=False),
        sa.Column("cp", sa.Text(), nullable=False),
        sa.Column("regimen", sa.Text(), nullable=False),
        sa.Column("uso_cfdi", sa.Text(), nullable=False),
        sa.Column("constancia_fecha", sa.Date(), nullable=True),
        sa.Column("documento_id", sa.Uuid(), nullable=True),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "documento_id"],
            ["documentos.consultorio_id", "documentos.id"],
            name=op.f("fk_perfiles_fiscales_documento_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_perfiles_fiscales_paciente_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_perfiles_fiscales_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_perfiles_fiscales")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_perfiles_fiscales_consultorio_id_id")
        ),
    )
    op.create_table(
        "tramite_historial",
        sa.Column("tramite_id", sa.Uuid(), nullable=False),
        sa.Column("de", sa.Text(), nullable=True),
        sa.Column("a", sa.Text(), nullable=False),
        sa.Column("por", sa.Uuid(), nullable=False),
        sa.Column(
            "en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.Column(
            "datos",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_tramite_historial_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "tramite_id"],
            ["tramites.consultorio_id", "tramites.id"],
            name=op.f("fk_tramite_historial_tramite_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_tramite_historial_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tramite_historial")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_tramite_historial_consultorio_id_id")
        ),
    )
    op.create_table(
        "adendas",
        sa.Column("consulta_id", sa.Uuid(), nullable=False),
        sa.Column("autor_id", sa.Uuid(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "autor_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_adendas_autor_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "consulta_id"],
            ["consultas.consultorio_id", "consultas.id"],
            name=op.f("fk_adendas_consulta_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_adendas_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_adendas")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_adendas_consultorio_id_id")),
    )
    op.create_table(
        "aplicaciones",
        sa.Column("pago_id", sa.Uuid(), nullable=False),
        sa.Column("linea_id", sa.Uuid(), nullable=False),
        sa.Column("monto_centavos", sa.BigInteger(), nullable=False),
        sa.Column("revierte_id", sa.Uuid(), nullable=True),
        sa.Column("creada_por", sa.Uuid(), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "monto_centavos <> 0 AND (monto_centavos > 0 OR revierte_id IS NOT NULL)",
            name=op.f("ck_aplicaciones_signo"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "creada_por"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_aplicaciones_creada_por"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "linea_id"],
            ["lineas_cargo.consultorio_id", "lineas_cargo.id"],
            name=op.f("fk_aplicaciones_linea_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "pago_id"],
            ["pagos.consultorio_id", "pagos.id"],
            name=op.f("fk_aplicaciones_pago_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "revierte_id"],
            ["aplicaciones.consultorio_id", "aplicaciones.id"],
            name=op.f("fk_aplicaciones_revierte_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_aplicaciones_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_aplicaciones")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_aplicaciones_consultorio_id_id")),
        sa.UniqueConstraint(
            "consultorio_id", "revierte_id", name=op.f("uq_aplicaciones_consultorio_id_revierte_id")
        ),
    )
    op.create_index(op.f("ix_aplicaciones_linea_id"), "aplicaciones", ["linea_id"], unique=False)
    op.create_index(op.f("ix_aplicaciones_pago_id"), "aplicaciones", ["pago_id"], unique=False)
    op.create_table(
        "audios_dictado",
        sa.Column("consulta_id", sa.Uuid(), nullable=False),
        sa.Column("archivo_id", sa.Uuid(), nullable=False),
        sa.Column("estado", sa.Text(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "estado IN ('procesado', 'pendiente de reintento', 'borrado')",
            name=op.f("ck_audios_dictado_estado"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "archivo_id"],
            ["archivos.consultorio_id", "archivos.id"],
            name=op.f("fk_audios_dictado_archivo_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "consulta_id"],
            ["consultas.consultorio_id", "consultas.id"],
            name=op.f("fk_audios_dictado_consulta_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_audios_dictado_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audios_dictado")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_audios_dictado_consultorio_id_id")
        ),
    )
    op.create_table(
        "recetas",
        sa.Column("folio", sa.Text(), nullable=False),
        sa.Column("consulta_id", sa.Uuid(), nullable=False),
        sa.Column("paciente_id", sa.Uuid(), nullable=False),
        sa.Column("medico_id", sa.Uuid(), nullable=False),
        sa.Column("estado", sa.Text(), server_default="emitida", nullable=False),
        sa.Column(
            "emitida_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("cancelada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_cancelacion", sa.Text(), nullable=True),
        sa.Column("copia_emisor", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("copia_paciente", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("estado IN ('emitida', 'cancelada')", name=op.f("ck_recetas_estado")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "consulta_id"],
            ["consultas.consultorio_id", "consultas.id"],
            name=op.f("fk_recetas_consulta_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "medico_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f("fk_recetas_medico_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "paciente_id"],
            ["pacientes.consultorio_id", "pacientes.id"],
            name=op.f("fk_recetas_paciente_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f("fk_recetas_")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recetas")),
        sa.UniqueConstraint(
            "consultorio_id", "folio", name=op.f("uq_recetas_consultorio_id_folio")
        ),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f("uq_recetas_consultorio_id_id")),
    )
    op.create_table(
        "receta_medicamentos",
        sa.Column("receta_id", sa.Uuid(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("generico", sa.Text(), nullable=False),
        sa.Column("presentacion", sa.Text(), nullable=False),
        sa.Column("dosis", sa.Text(), nullable=False),
        sa.Column("via", sa.Text(), nullable=False),
        sa.Column("frecuencia", sa.Text(), nullable=False),
        sa.Column("duracion", sa.Text(), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint("btrim(dosis) <> ''", name=op.f("ck_receta_medicamentos_dosis")),
        sa.CheckConstraint("btrim(duracion) <> ''", name=op.f("ck_receta_medicamentos_duracion")),
        sa.CheckConstraint(
            "btrim(frecuencia) <> ''", name=op.f("ck_receta_medicamentos_frecuencia")
        ),
        sa.CheckConstraint("btrim(generico) <> ''", name=op.f("ck_receta_medicamentos_generico")),
        sa.CheckConstraint(
            "btrim(presentacion) <> ''", name=op.f("ck_receta_medicamentos_presentacion")
        ),
        sa.CheckConstraint("btrim(via) <> ''", name=op.f("ck_receta_medicamentos_via")),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "receta_id"],
            ["recetas.consultorio_id", "recetas.id"],
            name=op.f("fk_receta_medicamentos_receta_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f("fk_receta_medicamentos_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receta_medicamentos")),
        sa.UniqueConstraint(
            "consultorio_id", "id", name=op.f("uq_receta_medicamentos_consultorio_id_id")
        ),
        sa.UniqueConstraint(
            "consultorio_id",
            "receta_id",
            "orden",
            name=op.f("uq_receta_medicamentos_consultorio_id_receta_id_orden"),
        ),
    )
    # ### end Alembic commands ###
    asegurar()


def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_table("receta_medicamentos")
    op.drop_table("recetas")
    op.drop_table("audios_dictado")
    op.drop_index(op.f("ix_aplicaciones_pago_id"), table_name="aplicaciones")
    op.drop_index(op.f("ix_aplicaciones_linea_id"), table_name="aplicaciones")
    op.drop_table("aplicaciones")
    op.drop_table("adendas")
    op.drop_table("tramite_historial")
    op.drop_table("perfiles_fiscales")
    op.drop_index(
        op.f("ix_pagos_consultorio_id_paciente_id_forma_referencia_norm"), table_name="pagos"
    )
    op.drop_index(op.f("ix_pagos_consultorio_id_fecha_caja_forma"), table_name="pagos")
    op.drop_table("pagos")
    op.drop_table("consultas")
    op.drop_table("consentimientos")
    op.drop_table("tramites")
    op.drop_table("pendientes")
    op.drop_table("lineas_cargo")
    op.drop_table("facturas")
    op.drop_table("documentos")
    op.drop_table("cortes_formas")
    op.drop_table("citas")
    op.drop_table("solicitudes_ia")
    op.drop_table("solicitudes")
    op.drop_table("sesiones")
    op.drop_table("recetas_frecuentes")
    op.drop_table("polizas")
    op.drop_table("notas_internas")
    op.drop_table("llaves_idempotencia")
    op.drop_table("ligas_documentos")
    op.drop_table("invitaciones")
    op.drop_table("cortes")
    op.drop_table("casos")
    op.drop_table("cargos")
    op.drop_table("cajas_aperturas")
    op.drop_table("bitacora")
    op.drop_table("usuarios")
    op.drop_table("sedes")
    op.drop_table("pacientes")
    op.drop_table("eventos")
    op.drop_table("contadores")
    op.drop_table("avisos_privacidad")
    op.drop_table("archivos")
    op.drop_index(op.f("ix_intentos_login_ip_creado_en"), table_name="intentos_login")
    op.drop_index(op.f("ix_intentos_login_correo_hash_creado_en"), table_name="intentos_login")
    op.drop_table("intentos_login")
    op.drop_table("consultorios")
    # ### end Alembic commands ###
    for nombre in FUNCIONES:
        op.execute(f"DROP FUNCTION IF EXISTS {nombre}()")

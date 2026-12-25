"""funciones previas a la sesión (ADR 0003)

Lo único que la aplicación puede leer antes de saber el consultorio. Cada función recibe un
correo, un hash de token o un slug completos y devuelve a lo más una fila.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25 17:10:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Columnas que `quirox_auth` puede leer, y nada más.
COLUMNAS = {
    "usuarios": "id, consultorio_id, correo, nombre, contrasena_hash, rol, activo",
    "sesiones": "id, consultorio_id, usuario_id, token_hash, usada_en, expira_en, revocada_en",
    "invitaciones": "id, consultorio_id, creada_por, correo, rol, token_hash, expira_en, "
    "usada_en, revocada_en",
    "ligas_documentos": "id, consultorio_id, paciente_id, token_hash, expira_en, revocada_en",
    "consultorios": "id, slug",
}

FUNCIONES = {
    "auth_usuario_por_correo(p_correo text)": (
        (
            "TABLE (id uuid, consultorio_id uuid, nombre text, rol text, contrasena_hash text, "
            "activo boolean)"
        ),
        """
        SELECT u.id, u.consultorio_id, u.nombre, u.rol, u.contrasena_hash, u.activo
        FROM public.usuarios u WHERE u.correo = p_correo
        """,
    ),
    "auth_sesion(p_token_hash text, p_inactividad interval)": (
        (
            "TABLE (id uuid, usuario_id uuid, consultorio_id uuid, nombre text, rol text, "
            "usada_en timestamptz)"
        ),
        """
        SELECT s.id, u.id, u.consultorio_id, u.nombre, u.rol, s.usada_en
        FROM public.sesiones s
        JOIN public.usuarios u ON u.id = s.usuario_id AND u.consultorio_id = s.consultorio_id
        WHERE s.token_hash = p_token_hash AND s.revocada_en IS NULL AND u.activo
          AND s.expira_en > now() AND s.usada_en > now() - p_inactividad
        """,
    ),
    "auth_invitacion(p_token_hash text)": (
        "TABLE (id uuid, consultorio_id uuid, correo text, rol text)",
        """
        SELECT i.id, i.consultorio_id, i.correo, i.rol
        FROM public.invitaciones i
        JOIN public.usuarios u ON u.id = i.creada_por AND u.consultorio_id = i.consultorio_id
        WHERE i.token_hash = p_token_hash AND i.usada_en IS NULL AND i.revocada_en IS NULL
          AND i.expira_en > now() AND u.activo
        """,
    ),
    "auth_liga(p_token_hash text)": (
        "TABLE (id uuid, consultorio_id uuid, paciente_id uuid)",
        """
        SELECT l.id, l.consultorio_id, l.paciente_id
        FROM public.ligas_documentos l
        WHERE l.token_hash = p_token_hash AND l.revocada_en IS NULL AND l.expira_en > now()
        """,
    ),
    "auth_consultorio_por_slug(p_slug text)": (
        "uuid",
        "SELECT c.id FROM public.consultorios c WHERE c.slug = p_slug",
    ),
}


def ser_miembro_de_auth(accion: str) -> None:
    """Quien migra sin ser superusuario necesita ser miembro del dueño para dar o borrar."""
    sentencia = {
        "GRANT": "GRANT quirox_auth TO CURRENT_USER",
        "REVOKE": "REVOKE quirox_auth FROM CURRENT_USER",
    }[accion]
    op.execute(
        f"""
        DO $$ BEGIN
            IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
                {sentencia};
            END IF;
        END $$
        """
    )


def upgrade() -> None:
    for tabla, columnas in COLUMNAS.items():
        op.execute(f"GRANT SELECT ({columnas}) ON {tabla} TO quirox_auth")
        op.execute(
            f"CREATE POLICY previa_a_la_sesion ON {tabla} FOR SELECT TO quirox_auth USING (true)"
        )
    ser_miembro_de_auth("GRANT")
    # Para ser dueño de una función hace falta CREATE en el esquema; se retira al terminar.
    op.execute("GRANT CREATE ON SCHEMA public TO quirox_auth")
    for firma, (devuelve, cuerpo) in FUNCIONES.items():
        op.execute(
            f"CREATE FUNCTION {firma} RETURNS {devuelve} LANGUAGE sql STABLE SECURITY DEFINER "
            f"SET search_path = pg_catalog, public, pg_temp AS $f${cuerpo}$f$"
        )
        op.execute(f"REVOKE ALL ON FUNCTION {firma} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {firma} TO quirox_app")
        op.execute(f"ALTER FUNCTION {firma} OWNER TO quirox_auth")
    op.execute("REVOKE CREATE ON SCHEMA public FROM quirox_auth")
    ser_miembro_de_auth("REVOKE")


def downgrade() -> None:
    ser_miembro_de_auth("GRANT")
    for firma in FUNCIONES:
        op.execute(f"DROP FUNCTION {firma}")
    ser_miembro_de_auth("REVOKE")
    for tabla, columnas in COLUMNAS.items():
        op.execute(f"DROP POLICY previa_a_la_sesion ON {tabla}")
        op.execute(f"REVOKE SELECT ({columnas}) ON {tabla} FROM quirox_auth")

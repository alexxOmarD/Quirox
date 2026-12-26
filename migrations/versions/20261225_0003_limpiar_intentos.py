"""limpieza de intentos de login

`quirox_app` no puede borrar intentos: podría saltarse el límite. Esta función solo borra los que
ya no cuentan para ninguno, y su dueño no puede tocar otra tabla.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25 18:20:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def como_miembro(sentencia: str) -> None:
    """Quien migra sin ser superusuario necesita ser miembro del dueño de la función."""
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
    op.execute("GRANT USAGE ON SCHEMA public TO quirox_owner")
    op.execute("GRANT DELETE, SELECT (creado_en) ON intentos_login TO quirox_owner")
    como_miembro("GRANT quirox_owner TO CURRENT_USER")
    op.execute("GRANT CREATE ON SCHEMA public TO quirox_owner")
    # `login_ventana_min` y `login_bloqueo_min` no pasan de un día (app/config.py).
    op.execute(
        "CREATE FUNCTION limpiar_intentos_login() RETURNS void LANGUAGE sql VOLATILE "
        "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $f$ "
        "DELETE FROM public.intentos_login WHERE creado_en < now() - interval '7 days' $f$"
    )
    op.execute("REVOKE ALL ON FUNCTION limpiar_intentos_login() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION limpiar_intentos_login() TO quirox_app")
    op.execute("ALTER FUNCTION limpiar_intentos_login() OWNER TO quirox_owner")
    op.execute("REVOKE CREATE ON SCHEMA public FROM quirox_owner")
    como_miembro("REVOKE quirox_owner FROM CURRENT_USER")


def downgrade() -> None:
    como_miembro("GRANT quirox_owner TO CURRENT_USER")
    op.execute("DROP FUNCTION limpiar_intentos_login()")
    como_miembro("REVOKE quirox_owner FROM CURRENT_USER")
    op.execute("REVOKE DELETE, SELECT (creado_en) ON intentos_login FROM quirox_owner")
    op.execute("REVOKE USAGE ON SCHEMA public FROM quirox_owner")

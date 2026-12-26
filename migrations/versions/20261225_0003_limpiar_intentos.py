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


def si_migra_otro(sentencia: str, *, superusuario: bool = True) -> None:
    """Permisos que `quirox_owner` necesita solo si quien migra es otra cuenta.

    Si migra él mismo ya es dueño de todo: darse permisos falla y quitárselos lo dejaría sin ellos.
    Con `superusuario=False` tampoco se ejecuta para un superusuario, que no necesita ser miembro.
    """
    excepto = "" if superusuario else "AND NOT rolsuper"
    op.execute(
        f"""
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = current_user AND rolname <> 'quirox_owner' {excepto}
            ) THEN
                {sentencia};
            END IF;
        END $$
        """
    )


def upgrade() -> None:
    si_migra_otro("GRANT USAGE ON SCHEMA public TO quirox_owner")
    si_migra_otro("GRANT DELETE, SELECT (creado_en) ON intentos_login TO quirox_owner")
    si_migra_otro("GRANT quirox_owner TO CURRENT_USER", superusuario=False)
    si_migra_otro("GRANT CREATE ON SCHEMA public TO quirox_owner")
    # `login_ventana_min` y `login_bloqueo_min` no pasan de un día (app/config.py).
    op.execute(
        "CREATE FUNCTION limpiar_intentos_login() RETURNS void LANGUAGE sql VOLATILE "
        "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $f$ "
        "DELETE FROM public.intentos_login WHERE creado_en < now() - interval '7 days' $f$"
    )
    op.execute("REVOKE ALL ON FUNCTION limpiar_intentos_login() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION limpiar_intentos_login() TO quirox_app")
    op.execute("ALTER FUNCTION limpiar_intentos_login() OWNER TO quirox_owner")
    si_migra_otro("REVOKE CREATE ON SCHEMA public FROM quirox_owner")
    si_migra_otro("REVOKE quirox_owner FROM CURRENT_USER", superusuario=False)


def downgrade() -> None:
    si_migra_otro("GRANT quirox_owner TO CURRENT_USER", superusuario=False)
    op.execute("DROP FUNCTION limpiar_intentos_login()")
    si_migra_otro("REVOKE quirox_owner FROM CURRENT_USER", superusuario=False)
    si_migra_otro("REVOKE DELETE, SELECT (creado_en) ON intentos_login FROM quirox_owner")
    si_migra_otro("REVOKE USAGE ON SCHEMA public FROM quirox_owner")

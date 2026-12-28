"""suscripciones para avisos push (QRX-027)

Aditiva y reversible (expand). El trigger borra la suscripción cuando su sesión se revoca, sea por
la app, por `app.operador` o a mano (runbook): así ningún camino para cerrar sesiones la olvida.
Corre con los permisos de quien revoca, así que RLS sigue aplicando.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-28 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

T = "suscripciones_push"
CONTEXTO = "NULLIF(current_setting('app.consultorio_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        T,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("sesion_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("p256dh", sa.Text(), nullable=False),
        sa.Column("auth", sa.Text(), nullable=False),
        sa.Column(
            "creada_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "usuario_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f(f"fk_{T}_usuario_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id", "sesion_id"],
            ["sesiones.consultorio_id", "sesiones.id"],
            name=op.f(f"fk_{T}_sesion_id"),
        ),
        sa.ForeignKeyConstraint(["consultorio_id"], ["consultorios.id"], name=op.f(f"fk_{T}_")),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{T}")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f(f"uq_{T}_consultorio_id_id")),
        sa.UniqueConstraint("endpoint", name=op.f(f"uq_{T}_endpoint")),
    )
    op.create_index(f"ix_{T}_consultorio_id_usuario_id", T, ["consultorio_id", "usuario_id"])
    op.create_index(f"ix_{T}_sesion_id", T, ["sesion_id"])
    op.execute(f"ALTER TABLE {T} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {T} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY por_consultorio ON {T} "
        f"USING (consultorio_id = {CONTEXTO}) WITH CHECK (consultorio_id = {CONTEXTO})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {T} TO quirox_app")
    op.execute(
        f"""
        CREATE FUNCTION borrar_suscripciones_de_la_sesion() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            DELETE FROM public.{T}
            WHERE sesion_id = NEW.id AND consultorio_id = NEW.consultorio_id;
            RETURN NULL;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER sesion_revocada AFTER UPDATE OF revocada_en ON sesiones FOR EACH ROW "
        "WHEN (NEW.revocada_en IS NOT NULL) EXECUTE FUNCTION borrar_suscripciones_de_la_sesion()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER sesion_revocada ON sesiones")
    op.execute("DROP FUNCTION borrar_suscripciones_de_la_sesion()")
    op.drop_table(T)

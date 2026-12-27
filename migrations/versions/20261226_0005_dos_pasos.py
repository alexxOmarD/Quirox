"""segundo paso del login: TOTP, códigos de respaldo y boleto pendiente (spec 001, QRX-030)

Aditiva y reversible (expand). El secreto TOTP se guarda cifrado con una llave del entorno.
El boleto empieza con el id del consultorio: el segundo paso fija el consultorio y lo busca
con RLS, así que no hace falta otra función previa a la sesión (ADR 0003).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLAS = ("segundos_factores", "codigos_respaldo", "boletos_2fa")
CONTEXTO = "NULLIF(current_setting('app.consultorio_id', true), '')::uuid"


def _base(nombre: str, *columnas: sa.Column) -> None:
    op.create_table(
        nombre,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("consultorio_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        *columnas,
        sa.ForeignKeyConstraint(
            ["consultorio_id", "usuario_id"],
            ["usuarios.consultorio_id", "usuarios.id"],
            name=op.f(f"fk_{nombre}_usuario_id"),
        ),
        sa.ForeignKeyConstraint(
            ["consultorio_id"], ["consultorios.id"], name=op.f(f"fk_{nombre}_")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{nombre}")),
        sa.UniqueConstraint("consultorio_id", "id", name=op.f(f"uq_{nombre}_consultorio_id_id")),
    )


def upgrade() -> None:
    ahora = sa.text("now()")
    _base(
        "segundos_factores",
        sa.Column("secreto_cifrado", sa.LargeBinary(), nullable=False),
        sa.Column("activo_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_paso", sa.BigInteger(), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=ahora, nullable=False),
        sa.UniqueConstraint("usuario_id", name=op.f("uq_segundos_factores_usuario_id")),
    )
    _base(
        "codigos_respaldo",
        sa.Column("codigo_hash", sa.Text(), nullable=False),
        sa.Column("usado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=ahora, nullable=False),
        sa.UniqueConstraint(
            "usuario_id", "codigo_hash", name=op.f("uq_codigos_respaldo_usuario_id_codigo_hash")
        ),
    )
    _base(
        "boletos_2fa",
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=ahora, nullable=False),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("intentos", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.UniqueConstraint("token_hash", name=op.f("uq_boletos_2fa_token_hash")),
    )
    for tabla in TABLAS:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY por_consultorio ON {tabla} "
            f"USING (consultorio_id = {CONTEXTO}) WITH CHECK (consultorio_id = {CONTEXTO})"
        )
    # Un boleto agotado o consumido se borra: no queda nada que adivinar después.
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {', '.join(TABLAS)} TO quirox_app")
    op.execute("GRANT DELETE ON boletos_2fa, segundos_factores, codigos_respaldo TO quirox_app")


def downgrade() -> None:
    for tabla in reversed(TABLAS):
        op.drop_table(tabla)

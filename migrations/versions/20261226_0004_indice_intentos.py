"""índice por fecha para limpiar intentos de login

Cada login correcto borra los intentos viejos; sin este índice recorre la tabla completa.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26 09:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_intentos_login_creado_en", "intentos_login", ["creado_en"])


def downgrade() -> None:
    op.drop_index("ix_intentos_login_creado_en", table_name="intentos_login")

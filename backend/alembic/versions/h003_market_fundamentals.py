"""Fork: asset page — Yahoo fundamentals cached per symbol

Revision ID: h003
Revises: h002

Fork-only migration (cabraljv/securo, branch homelab).
"""

import sqlalchemy as sa

from alembic import op

revision = "h003"
down_revision = "h002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_fundamentals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(48), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("symbol", name="uq_market_fundamentals_symbol"),
    )


def downgrade() -> None:
    op.drop_table("market_fundamentals")

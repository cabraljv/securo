"""Fork: investments tab — market prices, index series, proventos, portfolio snapshots

Revision ID: h002
Revises: h001

Fork-only migration (cabraljv/securo, branch homelab).
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "h002"
down_revision = "h001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_prices",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(48), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("close", sa.Numeric(18, 6), nullable=False),
        sa.Column("adj_factor", sa.Numeric(20, 10), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("symbol", "date", name="uq_market_prices_symbol_date"),
    )
    op.create_index("ix_market_prices_symbol", "market_prices", ["symbol"])

    op.create_table(
        "market_dividends",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(48), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 8), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("symbol", "ex_date", name="uq_market_dividends_symbol_ex"),
    )
    op.create_index("ix_market_dividends_symbol", "market_dividends", ["symbol"])

    op.create_table(
        "index_values",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("index_code", sa.String(16), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(20, 10), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("index_code", "date", name="uq_index_values_code_date"),
    )

    op.create_table(
        "asset_incomes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "asset_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Numeric(20, 8), nullable=True),
        sa.Column("amount_per_unit", sa.Numeric(28, 12), nullable=True),
        sa.Column("gross_amount", sa.Numeric(15, 2), nullable=False),
        sa.Column("tax_withheld", sa.Numeric(15, 2), nullable=False),
        sa.Column("amount", sa.Numeric(15, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=True),
        sa.Column("pay_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("dismissed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_asset_incomes_workspace_id", "asset_incomes", ["workspace_id"])
    op.create_index("ix_asset_incomes_asset_id", "asset_incomes", ["asset_id"])
    op.create_index("ix_asset_incomes_pay_date", "asset_incomes", ["pay_date"])

    op.create_table(
        "portfolio_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("scope", sa.String(36), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("market_value", sa.Numeric(19, 2), nullable=False),
        sa.Column("invested", sa.Numeric(19, 2), nullable=False),
        sa.Column("net_flow", sa.Numeric(19, 2), nullable=False),
        sa.Column("income", sa.Numeric(19, 2), nullable=False),
        sa.Column("quota", sa.Numeric(20, 10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "workspace_id", "scope", "date", "currency", name="uq_portfolio_snapshots_scope_day"
        ),
    )
    op.create_index("ix_portfolio_snapshots_workspace_id", "portfolio_snapshots", ["workspace_id"])


def downgrade() -> None:
    op.drop_table("portfolio_snapshots")
    op.drop_table("asset_incomes")
    op.drop_table("index_values")
    op.drop_table("market_dividends")
    op.drop_table("market_prices")

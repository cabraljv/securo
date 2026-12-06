"""Fork: categories screen — group/total spending limits, income groups, category order, tags

Revision ID: h001
Revises: 156

Fork-only migration (cabraljv/securo, branch homelab). When upstream adds a
migration after 156, point this one's down_revision at the new upstream head.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "h001"
down_revision = "156"
branch_labels = None
depends_on = None

# Names the default "income" group has in every language Securo seeds
_INCOME_NAMES = [
    "Bevételek", "Einkommen", "Entrate", "Income", "Ingresos", "Inkomen", "Przychody",
    "Príjmy", "Příjmy", "Renda", "Rendimentos", "Revenus", "Εισόδημα", "Доходи",
    "Доходы", "הכנסות", "आय", "収入", "收入", "Receita", "Receitas",
]


def upgrade() -> None:
    op.add_column(
        "category_groups",
        sa.Column("is_income", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "categories",
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    groups = sa.table("category_groups", sa.column("name", sa.String), sa.column("is_income", sa.Boolean))
    op.execute(groups.update().where(groups.c.name.in_(_INCOME_NAMES)).values(is_income=True))

    op.create_table(
        "spending_limits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "workspace_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "group_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("category_groups.id", ondelete="CASCADE"), nullable=True,
        ),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(15, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_spending_limits_workspace_id", "spending_limits", ["workspace_id"])
    op.create_index(
        "uq_spending_limits_group_month", "spending_limits", ["workspace_id", "group_id", "month"],
        unique=True, postgresql_where=sa.text("group_id IS NOT NULL"),
    )
    op.create_index(
        "uq_spending_limits_total_month", "spending_limits", ["workspace_id", "month"],
        unique=True, postgresql_where=sa.text("group_id IS NULL"),
    )

    op.create_table(
        "tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "workspace_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("color", sa.String(7), nullable=False, server_default="#6B7280"),
        sa.Column("icon", sa.String(50), nullable=False, server_default="tag"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_tags_workspace_id", "tags", ["workspace_id"])
    op.create_index("uq_tags_workspace_name", "tags", ["workspace_id", "name"], unique=True)


def downgrade() -> None:
    op.drop_table("tags")
    op.drop_table("spending_limits")
    op.drop_column("categories", "position")
    op.drop_column("category_groups", "is_income")

"""Spending limits for a category group or for the whole month (fork).

A category's own limit stays in `budgets`. This table holds the two limits the
categories screen adds on top of it: one per category group ("Moradia: R$ 2.800")
and one for the month's total spending (`group_id` NULL).

A row means "from `month` on": the limit of a month is the most recent row whose
month is that month or earlier, so setting a limit carries it into the months
after it, and the month before keeps its own. A row with `amount` NULL ends a
limit from that month on.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SpendingLimit(Base):
    __tablename__ = "spending_limits"
    __table_args__ = (
        # One row per (group, month), and one total per month. Two partial
        # indexes because a NULL group_id never collides in a plain one.
        Index(
            "uq_spending_limits_group_month",
            "workspace_id", "group_id", "month",
            unique=True,
            postgresql_where=text("group_id IS NOT NULL"),
            sqlite_where=text("group_id IS NOT NULL"),
        ),
        Index(
            "uq_spending_limits_total_month",
            "workspace_id", "month",
            unique=True,
            postgresql_where=text("group_id IS NULL"),
            sqlite_where=text("group_id IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("category_groups.id", ondelete="CASCADE"), nullable=True
    )
    month: Mapped[date] = mapped_column(Date)  # first day of the month it starts
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(precision=15, scale=2), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

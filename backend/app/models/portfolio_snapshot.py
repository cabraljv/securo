"""Daily state of a workspace's investments (fork: investments tab).

Derived data: ``portfolio_snapshot_service.rebuild`` writes it from the
holdings, their ledgers, market prices and exchange rates, and can always
write it again, so it is left out of backups. One row per day, per scope
(``total`` or an asset group id) and per currency (BRL and USD), so the
screen switches currency without recomputing anything.

``quota`` is the value of one share of the portfolio (sistema de cotas,
time-weighted): it starts at 1 on the first contribution and only moves with
the market, never with money coming in or out.
"""

import uuid
from datetime import date as _date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

TOTAL_SCOPE = "total"


class PortfolioSnapshot(Base):
    __tablename__ = "portfolio_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "scope", "date", "currency", name="uq_portfolio_snapshots_scope_day"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    # "total", or the id of an asset group
    scope: Mapped[str] = mapped_column(String(36))
    date: Mapped[_date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    market_value: Mapped[Decimal] = mapped_column(Numeric(precision=19, scale=2))
    invested: Mapped[Decimal] = mapped_column(Numeric(precision=19, scale=2))
    # Money in (buys) minus money out (sells, proventos) on the day
    net_flow: Mapped[Decimal] = mapped_column(Numeric(precision=19, scale=2))
    # Proventos received on the day
    income: Mapped[Decimal] = mapped_column(Numeric(precision=19, scale=2))
    quota: Mapped[Decimal] = mapped_column(Numeric(precision=20, scale=10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

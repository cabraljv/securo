"""Proventos: cash a holding paid out (fork: investments tab).

Dividends, JCP (juros sobre capital próprio), FII rendimentos and
amortizations. They live apart from ``asset_transactions`` on purpose: that
ledger is buys, sells and splits, and every reader of it (value charts,
synced-trade reconciliation, imports) counts its rows as moves in quantity.
A provento moves money, never units.

``source="market"`` rows are written by the dividend detection from the
symbol's announced dividends times the units held the day before the ex date.
They stay editable; deleting one only dismisses it (``dismissed``), so the
next detection run does not bring it back.
"""

import uuid
from datetime import date as _date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, false, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.asset import ASSET_QUANTITY_DECIMALS

INCOME_KINDS = ("dividend", "jcp", "income", "amortization")


class AssetIncome(Base):
    __tablename__ = "asset_incomes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))  # dividend, jcp, income, amortization
    # Units that earned it and the amount per unit, when known
    quantity: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(precision=20, scale=ASSET_QUANTITY_DECIMALS), nullable=True
    )
    amount_per_unit: Mapped[Optional[Decimal]] = mapped_column(Numeric(precision=28, scale=12), nullable=True)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(precision=15, scale=2))
    tax_withheld: Mapped[Decimal] = mapped_column(Numeric(precision=15, scale=2), default=Decimal("0"))
    # Net of tax: what reached the account
    amount: Mapped[Decimal] = mapped_column(Numeric(precision=15, scale=2))
    currency: Mapped[str] = mapped_column(String(3))
    ex_date: Mapped[Optional[_date]] = mapped_column(Date, nullable=True)
    pay_date: Mapped[_date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")  # manual, market
    dismissed: Mapped[bool] = mapped_column(Boolean, server_default=false(), default=False)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

"""Public market data shared by every workspace (fork: investments tab).

Daily closes, index series and announced dividends are facts about the market,
not about anyone's money: one row serves every workspace that holds the
symbol, so they carry no ``workspace_id`` (listed with that reason in
``tests/test_workspace_boundary_schema.py``). Jobs fill them once a day; the
screens only read them and never call the sources themselves.
"""

from datetime import date as _date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, DateTime, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MarketPrice(Base):
    """One closing price of a symbol on a trading day.

    The close is stored as quoted that day, not adjusted for later splits:
    the quantity comes from the ledger, which already applies its splits.
    """

    __tablename__ = "market_prices"
    __table_args__ = (UniqueConstraint("symbol", "date", name="uq_market_prices_symbol_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(48), index=True)
    date: Mapped[_date] = mapped_column(Date)
    close: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=6))
    # Factor that turns this close into the split-adjusted one, when the source says.
    adj_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(precision=20, scale=10), nullable=True)
    currency: Mapped[str] = mapped_column(String(3))
    source: Mapped[str] = mapped_column(String(20))  # yahoo, tesouro
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MarketDividend(Base):
    """A cash distribution a symbol paid per share, by its ex date (Yahoo)."""

    __tablename__ = "market_dividends"
    __table_args__ = (UniqueConstraint("symbol", "ex_date", name="uq_market_dividends_symbol_ex"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(48), index=True)
    ex_date: Mapped[_date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=8))  # per share
    currency: Mapped[str] = mapped_column(String(3))
    source: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# index_code values and what `value` means for each
INDEX_KINDS = {
    "CDI": "rate_daily",  # % per day (SGS 12)
    "SELIC": "rate_daily",  # % per day (SGS 11)
    "IPCA": "rate_monthly",  # % in the month, dated on the 1st (SGS 433)
    "IBOV": "level",  # points (^BVSP)
    "IFIX": "level",  # points (IFIX.SA)
    "SPX": "level",  # points (^GSPC)
    "USDBRL": "level",  # BRL per USD, PTAX sell (SGS 1)
}


class IndexValue(Base):
    """One observation of an index, rate or exchange-rate series."""

    __tablename__ = "index_values"
    __table_args__ = (UniqueConstraint("index_code", "date", name="uq_index_values_code_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    index_code: Mapped[str] = mapped_column(String(16))
    date: Mapped[_date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(precision=20, scale=10))
    kind: Mapped[str] = mapped_column(String(16))  # rate_daily, rate_monthly, level
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

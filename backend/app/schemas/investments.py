"""Schemas of the investments tab (fork)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class AssetIncomeCreate(BaseModel):
    asset_id: uuid.UUID
    kind: str  # dividend, jcp, income, amortization
    pay_date: date
    ex_date: Optional[date] = None
    quantity: Optional[Decimal] = Field(default=None, gt=0)
    amount_per_unit: Optional[Decimal] = Field(default=None, gt=0)
    # Gross amount; or quantity × amount_per_unit when left out
    gross_amount: Optional[Decimal] = Field(default=None, gt=0)
    tax_withheld: Optional[Decimal] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class AssetIncomeUpdate(BaseModel):
    kind: Optional[str] = None
    pay_date: Optional[date] = None
    ex_date: Optional[date] = None
    quantity: Optional[Decimal] = Field(default=None, gt=0)
    amount_per_unit: Optional[Decimal] = Field(default=None, gt=0)
    gross_amount: Optional[Decimal] = Field(default=None, gt=0)
    tax_withheld: Optional[Decimal] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class AssetIncomeRead(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    asset_name: Optional[str] = None
    ticker: Optional[str] = None
    asset_class: Optional[str] = None
    kind: str
    quantity: Optional[Decimal] = None
    amount_per_unit: Optional[Decimal] = None
    gross_amount: Decimal
    tax_withheld: Decimal
    amount: Decimal
    currency: str
    ex_date: Optional[date] = None
    pay_date: date
    source: str
    notes: Optional[str] = None


class InvestmentsSummary(BaseModel):
    currency: str
    available_currencies: list[str]
    as_of: Optional[date] = None
    first_date: Optional[date] = None
    market_value: Decimal = Decimal("0")
    invested: Decimal = Decimal("0")
    gain: Decimal = Decimal("0")
    gain_pct: Optional[float] = None
    period_start: Optional[date] = None
    period_return: Optional[float] = None
    period_gain: Optional[Decimal] = None
    income_12m: Decimal = Decimal("0")
    income_period: Decimal = Decimal("0")
    market_history_enabled: bool = False
    fx_ptax_enabled: bool = False
    # Holdings with a market symbol that has no stored price history yet
    missing_history: list[str] = []


class EvolutionPoint(BaseModel):
    date: date
    invested: Decimal
    market_value: Decimal
    gain: Decimal


class EvolutionRead(BaseModel):
    currency: str
    granularity: str
    points: list[EvolutionPoint]


class ReturnsPoint(BaseModel):
    date: date
    portfolio: Optional[float] = None
    indices: dict[str, Optional[float]] = {}


class ReturnsRead(BaseModel):
    currency: str
    start: Optional[date] = None
    end: Optional[date] = None
    points: list[ReturnsPoint]
    totals: dict[str, Optional[float]]
    available_indices: list[str]


class MonthlyReturnsYear(BaseModel):
    year: int
    months: list[Optional[float]]  # 12 entries, jan..dec
    year_return: Optional[float] = None
    accumulated: Optional[float] = None
    cdi_months: list[Optional[float]]
    cdi_year: Optional[float] = None


class MonthlyReturnsRead(BaseModel):
    currency: str
    years: list[MonthlyReturnsYear]


class AllocationSlice(BaseModel):
    key: str
    label: str
    asset_class: str
    value: Decimal
    weight: float


class AllocationRead(BaseModel):
    currency: str
    total: Decimal
    by_class: list[AllocationSlice]
    by_asset: list[AllocationSlice]


class HoldingRow(BaseModel):
    asset_id: uuid.UUID
    name: str
    ticker: Optional[str] = None
    symbol: Optional[str] = None
    logo_url: Optional[str] = None
    asset_class: str
    currency: str
    quantity: Optional[Decimal] = None
    average_price: Optional[Decimal] = None
    current_price: Optional[Decimal] = None
    value_native: Decimal
    value: Decimal
    invested: Optional[Decimal] = None
    gain: Optional[Decimal] = None
    gain_pct: Optional[float] = None
    day_change_pct: Optional[float] = None
    weight: float
    weight_in_class: float
    income_12m: Decimal = Decimal("0")
    synced: bool = False


class HoldingClass(BaseModel):
    asset_class: str
    value: Decimal
    invested: Optional[Decimal] = None
    gain: Optional[Decimal] = None
    weight: float
    holdings: list[HoldingRow]


class HoldingsRead(BaseModel):
    currency: str
    total: Decimal
    classes: list[HoldingClass]


class IncomeMonth(BaseModel):
    month: str  # YYYY-MM
    received: Decimal
    upcoming: Decimal
    by_kind: dict[str, Decimal]


class IncomeByAsset(BaseModel):
    asset_id: uuid.UUID
    name: str
    ticker: Optional[str] = None
    asset_class: str
    total: Decimal
    last_12m: Decimal
    yield_on_cost: Optional[float] = None


class IncomeRead(BaseModel):
    currency: str
    months: list[IncomeMonth]
    by_asset: list[IncomeByAsset]
    total_period: Decimal
    total_12m: Decimal
    upcoming_total: Decimal


class RebuildRead(BaseModel):
    rows: int
    dividends_detected: int


class PricePoint(BaseModel):
    date: date
    close: Decimal


class PositionPoint(BaseModel):
    date: date
    value: Decimal
    invested: Optional[Decimal] = None


class AssetTradePoint(BaseModel):
    date: date
    kind: str  # buy | sell | split
    quantity: Optional[Decimal] = None
    price: Optional[Decimal] = None
    total: Optional[Decimal] = None
    old_units: Optional[int] = None
    new_units: Optional[int] = None
    source: str
    notes: Optional[str] = None


class DividendYear(BaseModel):
    year: int
    per_share: Decimal
    yield_pct: Optional[float] = None  # per share over the year's last close (the latest one this year)


class DividendEventRead(BaseModel):
    ex_date: date
    amount: Decimal  # per share, in the symbol's currency


class AssetRisk(BaseModel):
    volatility_12m: Optional[float] = None  # annualised, fraction
    max_drawdown_12m: Optional[float] = None  # fraction, negative
    high_52w: Optional[Decimal] = None
    low_52w: Optional[Decimal] = None


class AssetAnalyticsRead(BaseModel):
    """Everything the asset page shows (fork): position, prices, returns, proventos, fundamentals.

    Money is in the holding's own ``currency`` unless the field says
    ``display``; ``display_currency`` is the one the page was asked for.
    """

    asset_id: uuid.UUID
    name: str
    ticker: Optional[str] = None
    symbol: Optional[str] = None
    asset_class: str
    currency: str
    display_currency: str
    logo_url: Optional[str] = None
    synced: bool = False
    is_archived: bool = False
    can_trade: bool = False
    closed: bool = False
    sell_date: Optional[date] = None
    maturity_date: Optional[date] = None
    issuer: Optional[str] = None
    rate: Optional[str] = None
    wallet: Optional[str] = None

    quantity: Optional[Decimal] = None
    average_price: Optional[Decimal] = None
    current_price: Optional[Decimal] = None
    price_date: Optional[date] = None
    day_change_pct: Optional[float] = None
    value: Optional[Decimal] = None
    value_display: Optional[Decimal] = None
    weight: Optional[float] = None
    invested: Optional[Decimal] = None
    gain: Optional[Decimal] = None
    gain_pct: Optional[float] = None
    realized_gain: Optional[Decimal] = None
    total_bought: Optional[Decimal] = None
    total_return: Optional[Decimal] = None  # unrealized + realized + proventos received
    total_return_pct: Optional[float] = None  # over everything ever bought
    first_trade_date: Optional[date] = None
    holding_days: Optional[int] = None

    income_received: Decimal = Decimal("0")  # net
    income_received_gross: Decimal = Decimal("0")
    income_12m: Decimal = Decimal("0")
    income_upcoming: Decimal = Decimal("0")
    yield_on_cost_12m: Optional[float] = None
    dy_12m: Optional[float] = None
    dividends_per_share_12m: Optional[Decimal] = None
    dividend_years: list[DividendYear] = []
    dividend_events: list[DividendEventRead] = []

    price_returns: dict[str, Optional[float]] = {}
    risk: AssetRisk = AssetRisk()

    prices: list[PricePoint] = []
    position: list[PositionPoint] = []
    trades: list[AssetTradePoint] = []
    incomes: list[AssetIncomeRead] = []

    fundamentals: Optional[dict] = None
    fundamentals_as_of: Optional[date] = None

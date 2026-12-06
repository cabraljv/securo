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

"""Daily portfolio snapshots in BRL and USD, with the quota (cota) series (fork).

``rebuild`` replays a workspace's investments day by day, from the first day
anything was held to today, and writes one ``portfolio_snapshots`` row per
day, per scope (the whole portfolio and each asset group) and per currency.
The screen only reads those rows.

How each holding is valued, in its own currency, on day d:

* **Trade ledger** (buys, sells, splits typed or imported here): quantity held
  at d times the close of d (``market_prices``), falling back to the stored
  daily price, then to the last trade's price. Money in is what the buys
  cost with fees; money out is what the sells brought in. Invested is the
  cost basis of the units held (preço médio).
* **Valuations only** (a bank-synced holding, a manual one): the last stored
  valuation on or before d. When the holding has a B3 symbol and a share
  count, the count times the close of d values it between valuations, so it
  moves with the market every day. Its first valuation is money in; later,
  a change in the share count priced at the day's unit value is money in or
  out, and a fixed-income balance that drops is a redemption. Invested starts
  at the purchase price the bank reports, or the first valuation.

Proventos (``asset_incomes``) are money out of the portfolio on their pay
date, so they count as return in the quota.

The quota starts at 1 and follows C_d = C_{d-1} * (V_d - F_d) / V_{d-1}, where
V is the market value and F the day's net flow: money in and out never moves
it, only the market does (time-weighted return, the sistema de cotas of
Brazilian funds).

USD and BRL are both written: every value and flow is converted at the day's
rate (PTAX, then the ``fx_rates`` table), so the dollar view carries the
exchange rate's own move. A currency with no rate at all is left out.
"""

from __future__ import annotations

import logging
import uuid
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.models.asset import Asset
from app.models.asset_income import AssetIncome
from app.models.asset_transaction import AssetTransaction
from app.models.asset_value import AssetValue
from app.models.fx_rate import FxRate
from app.models.portfolio_snapshot import TOTAL_SCOPE, PortfolioSnapshot
from app.services import asset_service, index_service, market_history_service
from app.services.investment_classes import asset_class, is_investment, market_symbol

logger = logging.getLogger(__name__)

SNAPSHOT_CURRENCIES = ("BRL", "USD")
ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")
QUOTA_Q = Decimal("0.0000000001")
# Unit-value moves past this ratio between two valuations look like a split
_SPLIT_RATIO = Decimal("0.6")
_FIXED_INCOME_CLASSES = ("fixed_income", "treasury", "funds")


def _d(value) -> Decimal:
    return Decimal(str(value or 0))


class StepSeries:
    """Sorted (date, value) points read as "the last value on or before a day"."""

    def __init__(self, points: list[tuple[date, Decimal]]):
        points = sorted(points)
        self.dates = [d for d, _ in points]
        self.values = [v for _, v in points]

    def __bool__(self) -> bool:
        return bool(self.dates)

    def on(self, day: date, *, before_first: bool = False) -> Optional[Decimal]:
        if not self.dates:
            return None
        i = bisect_right(self.dates, day)
        if i:
            return self.values[i - 1]
        return self.values[0] if before_first else None


class RateBook:
    """Units of each currency per USD, by day."""

    def __init__(self, per_usd: dict[str, StepSeries]):
        self.per_usd = per_usd

    def has(self, currency: str) -> bool:
        return currency == "USD" or bool(self.per_usd.get(currency))

    def rate(self, currency: str, day: date) -> Optional[Decimal]:
        if currency == "USD":
            return ONE
        series = self.per_usd.get(currency)
        if not series:
            return None
        return series.on(day, before_first=True)

    def convert(self, amount: Decimal, from_ccy: str, to_ccy: str, day: date) -> Optional[Decimal]:
        if from_ccy == to_ccy:
            return amount
        a = self.rate(from_ccy, day)
        b = self.rate(to_ccy, day)
        if not a or not b:
            return None
        return amount / a * b


async def rate_book(session: AsyncSession, currencies: set[str], start: date, end: date) -> RateBook:
    per_usd: dict[str, StepSeries] = {}
    wanted = {c for c in currencies if c != "USD"}
    if "BRL" in wanted:
        brl = await index_service.usd_brl(session, start, end)
        per_usd["BRL"] = StepSeries(list(zip(brl._dates, brl._values)))
    others = sorted(wanted - {"BRL"})
    if others:
        rows = await session.execute(
            select(FxRate.quote_currency, FxRate.date, FxRate.rate)
            .where(FxRate.base_currency == "USD", FxRate.quote_currency.in_(others))
            .order_by(FxRate.date)
        )
        points: dict[str, list[tuple[date, Decimal]]] = defaultdict(list)
        for quote, day, rate in rows.all():
            points[quote].append((day, Decimal(rate)))
        for quote, series in points.items():
            per_usd[quote] = StepSeries(series)
    return RateBook(per_usd)


@dataclass
class HoldingDays:
    """One holding replayed: value, flows, invested and proventos by day, in its currency."""

    asset: Asset
    scope: str
    values: dict[date, Decimal] = field(default_factory=dict)
    flows: dict[date, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    income: dict[date, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    # Invested changes: ("add", amount) or ("scale", factor), in order, by day
    invested_events: dict[date, list[tuple[str, Decimal]]] = field(default_factory=lambda: defaultdict(list))
    start: Optional[date] = None


def _ledger_days(
    holding: HoldingDays,
    trades: list[AssetTransaction],
    prices: market_history_service.PriceBook,
    stored_prices: StepSeries,
    end: date,
) -> None:
    asset = holding.asset
    symbol = market_symbol(asset)
    ordered = sorted(
        trades,
        key=lambda t: (t.date, 0 if t.kind == "split" else 1, t.created_at.timestamp() if t.created_at else 0.0),
    )
    if not ordered:
        return
    holding.start = ordered[0].date
    by_day: dict[date, list[AssetTransaction]] = defaultdict(list)
    for tx in ordered:
        by_day[tx.date].append(tx)
    qty = ZERO
    last_trade_price: Optional[Decimal] = None
    day = holding.start
    while day <= end:
        for tx in by_day.get(day, ()):
            q, p, fee = _d(tx.quantity), _d(tx.price), _d(tx.fee)
            if tx.kind == "buy":
                cost = q * p + fee
                holding.flows[day] += cost
                holding.invested_events[day].append(("add", cost))
                qty += q
                last_trade_price = p
            elif tx.kind == "sell":
                sold = min(q, qty)
                if qty > 0:
                    holding.invested_events[day].append(("scale", ONE - sold / qty))
                holding.flows[day] -= sold * p - fee
                qty -= sold
                last_trade_price = p
            elif tx.kind == "split" and tx.old_units and tx.new_units:
                qty = asset_service.split_units(
                    qty, tx.old_units, tx.new_units,
                    legacy_precision=bool(tx.legacy_quantity_precision),
                )
                if last_trade_price is not None:
                    last_trade_price = last_trade_price * Decimal(tx.old_units) / Decimal(tx.new_units)
        price = prices.on(symbol, day)
        if price is None:
            price = stored_prices.on(day)
        if price is None:
            price = last_trade_price
        if price is None and asset.last_price is not None:
            price = _d(asset.last_price)
        holding.values[day] = qty * (price or ZERO)
        day += timedelta(days=1)


def _valuation_days(
    holding: HoldingDays,
    rows: list[AssetValue],
    prices: market_history_service.PriceBook,
    end: date,
) -> None:
    asset = holding.asset
    points: list[tuple[date, Decimal, Optional[Decimal]]] = []
    by_date: dict[date, tuple[Decimal, Optional[Decimal]]] = {}
    for row in rows:  # last write wins on a date
        by_date[row.date] = (_d(row.amount), _d(row.price) if row.price else None)
    dates = sorted(by_date)
    for index, day in enumerate(dates):
        amount, price = by_date[day]
        seed = asset_service.is_historical_seed(asset, day, index == 0, index < len(dates) - 1)
        # A fixed-income seed is the purchase itself: keep it as the first money in
        if seed and asset_class(asset) not in _FIXED_INCOME_CLASSES:
            continue
        qty = (amount / price) if price and price > 0 and amount > 0 else None
        points.append((day, amount, qty))
    # A sell date (the provider's TOTAL_WITHDRAWAL, or one the person set) closes
    # the position: valuations from then on are dropped and the value goes to
    # zero that day, a redemption. Closed on or before its first valuation, it
    # was never held inside the tracked window.
    if asset.sell_date is not None:
        points = [p for p in points if p[0] < asset.sell_date]
        if not points:
            return
        points.append((asset.sell_date, ZERO, None))
    if not points:
        return
    symbol = market_symbol(asset)
    fixed_income = asset_class(asset) in _FIXED_INCOME_CLASSES
    holding.start = points[0][0]
    point_dates = [p[0] for p in points]
    initial_cost = _d(asset.purchase_price) if asset.purchase_price else None
    prev_value = ZERO
    prev_point: Optional[tuple[date, Decimal, Optional[Decimal]]] = None
    day = holding.start
    while day <= end:
        i = bisect_right(point_dates, day)
        point = points[i - 1]
        new_point = point[0] == day
        _, amount, qty = point
        value = amount
        if not new_point and qty and prices.has(symbol):
            close = prices.on(symbol, day)
            if close is not None and close > 0 and (prices.first_date(symbol) or day) <= day:
                value = qty * close
        if new_point:
            if prev_point is None or prev_value <= 0:
                # First valuation (or back from zero): all of it is money in
                if amount > 0:
                    holding.flows[day] += amount
                    first = prev_point is None and initial_cost is not None and initial_cost > 0
                    holding.invested_events[day].append(("add", initial_cost if first else amount))
            else:
                _, prev_amount, prev_qty = prev_point
                flow = ZERO
                if amount <= 0:
                    flow = -prev_value
                elif prev_qty and qty:
                    unit, prev_unit = amount / qty, prev_amount / prev_qty
                    ratio = unit / prev_unit if prev_unit > 0 else ONE
                    if _SPLIT_RATIO <= ratio <= ONE / _SPLIT_RATIO:
                        flow = (qty - prev_qty) * unit
                        if abs(flow) <= amount * Decimal("0.0001"):
                            flow = ZERO
                elif fixed_income and amount < prev_value:
                    flow = amount - prev_value
                if flow > 0:
                    holding.flows[day] += flow
                    holding.invested_events[day].append(("add", flow))
                elif flow < 0:
                    holding.flows[day] += flow
                    if prev_value > 0:
                        holding.invested_events[day].append(("scale", max(ZERO, ONE + flow / prev_value)))
            prev_point = point
        holding.values[day] = value
        prev_value = value
        day += timedelta(days=1)


@dataclass
class Totals:
    value: Decimal = ZERO
    flow: Decimal = ZERO
    income: Decimal = ZERO
    invested: Decimal = ZERO


async def _load(session: AsyncSession, workspace_id: uuid.UUID):
    assets = [
        a
        for a in (
            await session.execute(select(Asset).where(Asset.workspace_id == workspace_id))
        ).scalars()
        if is_investment(a)
    ]
    ids = [a.id for a in assets]
    trades: dict[uuid.UUID, list[AssetTransaction]] = defaultdict(list)
    values: dict[uuid.UUID, list[AssetValue]] = defaultdict(list)
    incomes: dict[uuid.UUID, list[AssetIncome]] = defaultdict(list)
    if ids:
        for tx in (
            await session.execute(
                select(AssetTransaction).where(
                    AssetTransaction.asset_id.in_(ids),
                    AssetTransaction.kind.in_(("buy", "sell", "split")),
                )
            )
        ).scalars():
            trades[tx.asset_id].append(tx)
        for row in (
            await session.execute(
                select(AssetValue)
                .where(AssetValue.asset_id.in_(ids))
                .order_by(AssetValue.date, AssetValue.id)
            )
        ).scalars():
            values[row.asset_id].append(row)
        for inc in (
            await session.execute(
                select(AssetIncome).where(
                    AssetIncome.asset_id.in_(ids), AssetIncome.dismissed.is_(False)
                )
            )
        ).scalars():
            incomes[inc.asset_id].append(inc)
    return assets, trades, values, incomes


def _ledger_position(trades: list[AssetTransaction]) -> tuple[Decimal, Decimal]:
    """Units the ledger ends on, and the largest lot it moved (for a tolerance)."""
    ordered = sorted(
        trades,
        key=lambda t: (t.date, 0 if t.kind == "split" else 1, t.created_at.timestamp() if t.created_at else 0.0),
    )
    qty = ZERO
    largest = ZERO
    for tx in ordered:
        q = _d(tx.quantity)
        largest = max(largest, q)
        if tx.kind == "buy":
            qty += q
        elif tx.kind == "sell":
            qty -= min(q, qty)
        elif tx.kind == "split" and tx.old_units and tx.new_units:
            qty = asset_service.split_units(
                qty, tx.old_units, tx.new_units, legacy_precision=bool(tx.legacy_quantity_precision)
            )
    return qty, largest


def uses_ledger(asset: Asset, trades: list[AssetTransaction]) -> bool:
    """Whether the holding's history comes from its trades rather than its valuations.

    A holding entered by hand with buys and sells always does. A synced one
    (its value comes from the provider) does too once its ledger, typically
    imported from another tracker, adds up to the position the provider
    reports (none once the position is closed): the trades then date every
    buy and sell exactly, back before the connection existed, where the
    provider's valuations only start on the first sync.
    """
    if not any(t.kind in ("buy", "sell") for t in trades):
        return False
    if asset.connection_id is None:
        return True
    if asset.units is None:
        return False
    qty, largest = _ledger_position(trades)
    target = ZERO if asset.sell_date is not None else _d(asset.units)
    tolerance = max(Decimal("0.0001"), largest * Decimal("0.000001"))
    return abs(qty - target) <= tolerance


async def compute(
    session: AsyncSession, workspace_id: uuid.UUID, end: Optional[date] = None
) -> dict[tuple[str, str], list[tuple[date, Totals, Decimal]]]:
    """Every day's totals and quota, by (scope, currency). Nothing is written."""
    end = end or app_today()
    assets, trades, values, incomes = await _load(session, workspace_id)
    symbols = {s for a in assets if (s := market_symbol(a))}
    starts: list[date] = []
    for a in assets:
        candidates = [t.date for t in trades.get(a.id, [])] + [v.date for v in values.get(a.id, [])]
        if candidates:
            starts.append(min(candidates))
    if not starts:
        return {}
    start = min(starts)
    prices = await market_history_service.price_book(session, symbols, start)

    holdings: list[HoldingDays] = []
    for asset in assets:
        scope = str(asset.group_id) if asset.group_id else None
        holding = HoldingDays(asset=asset, scope=scope or "")
        asset_trades = trades.get(asset.id, [])
        if uses_ledger(asset, asset_trades):
            stored = StepSeries(
                [(v.date, _d(v.price)) for v in values.get(asset.id, []) if v.price]
            )
            _ledger_days(holding, asset_trades, prices, stored, end)
        else:
            _valuation_days(holding, values.get(asset.id, []), prices, end)
        for inc in incomes.get(asset.id, []):
            if inc.pay_date <= end:
                holding.income[inc.pay_date] += _d(inc.amount)
                holding.flows[inc.pay_date] -= _d(inc.amount)
        if holding.start is not None or holding.income:
            holdings.append(holding)
    if not holdings:
        return {}

    currencies = {h.asset.currency for h in holdings}
    rates = await rate_book(session, currencies | set(SNAPSHOT_CURRENCIES), start, end)
    out: dict[tuple[str, str], list[tuple[date, Totals, Decimal]]] = {}
    scopes = [TOTAL_SCOPE] + sorted({h.scope for h in holdings if h.scope})
    for currency in SNAPSHOT_CURRENCIES:
        if not all(c == currency or (rates.has(c) and rates.has(currency)) for c in currencies):
            logger.info("No %s rate for workspace %s; skipping that currency", currency, workspace_id)
            continue
        # Invested per holding, in this currency
        invested_now: dict[int, Decimal] = defaultdict(Decimal)
        quota: dict[str, Decimal] = {s: ONE for s in scopes}
        prev_value: dict[str, Decimal] = {s: ZERO for s in scopes}
        rows: dict[str, list[tuple[date, Totals, Decimal]]] = {s: [] for s in scopes}
        day = start
        while day <= end:
            totals = {s: Totals() for s in scopes}
            for index, h in enumerate(holdings):
                ccy = h.asset.currency
                for kind, amount in h.invested_events.get(day, ()):
                    if kind == "add":
                        converted = rates.convert(amount, ccy, currency, day) or ZERO
                        invested_now[index] += converted
                    else:
                        invested_now[index] *= amount
                value = h.values.get(day, ZERO)
                flow = h.flows.get(day, ZERO)
                income = h.income.get(day, ZERO)
                if not (value or flow or income or invested_now[index]):
                    continue
                v = rates.convert(value, ccy, currency, day) or ZERO
                f = rates.convert(flow, ccy, currency, day) or ZERO
                inc = rates.convert(income, ccy, currency, day) or ZERO
                inv = invested_now[index] if value > 0 else ZERO
                for scope in (TOTAL_SCOPE, h.scope) if h.scope else (TOTAL_SCOPE,):
                    t = totals[scope]
                    t.value += v
                    t.flow += f
                    t.income += inc
                    t.invested += inv
            for scope in scopes:
                t = totals[scope]
                before = prev_value[scope]
                if before > 0:
                    base = t.value - t.flow
                    if base > 0:
                        quota[scope] *= base / before
                elif t.flow > 0 and t.value > 0:
                    quota[scope] *= t.value / t.flow
                quota[scope] = quota[scope].quantize(QUOTA_Q)
                prev_value[scope] = t.value
                if t.value or t.flow or rows[scope]:
                    rows[scope].append((day, t, quota[scope]))
            day += timedelta(days=1)
        for scope in scopes:
            if rows[scope]:
                out[(scope, currency)] = rows[scope]
    return out


async def rebuild(session: AsyncSession, workspace_id: uuid.UUID) -> int:
    """Rewrite every snapshot of a workspace. Returns the number of rows."""
    series = await compute(session, workspace_id)
    await session.execute(delete(PortfolioSnapshot).where(PortfolioSnapshot.workspace_id == workspace_id))
    count = 0
    for (scope, currency), rows in series.items():
        for day, totals, quota in rows:
            session.add(
                PortfolioSnapshot(
                    workspace_id=workspace_id,
                    scope=scope,
                    date=day,
                    currency=currency,
                    market_value=totals.value.quantize(CENT),
                    invested=totals.invested.quantize(CENT),
                    net_flow=totals.flow.quantize(CENT),
                    income=totals.income.quantize(CENT),
                    quota=quota,
                )
            )
            count += 1
    await session.commit()
    return count


async def rebuild_all(session: AsyncSession) -> dict[str, int]:
    """Every workspace that holds an investment."""
    from app.models.workspace import Workspace

    ids = list(
        (
            await session.execute(
                select(Workspace.id).where(Workspace.id.in_(select(Asset.workspace_id).distinct()))
            )
        ).scalars()
    )
    stats = {"workspaces": 0, "rows": 0, "failed": 0}
    for workspace_id in ids:
        try:
            stats["rows"] += await rebuild(session, workspace_id)
            stats["workspaces"] += 1
        except Exception as exc:  # noqa: BLE001 - one workspace never stops the rest
            await session.rollback()
            stats["failed"] += 1
            logger.warning("Snapshot rebuild failed for workspace %s: %s", workspace_id, exc)
    return stats

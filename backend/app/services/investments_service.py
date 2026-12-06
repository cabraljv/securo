"""Reads for the investments tab (fork).

The charts read ``portfolio_snapshots`` (``ensure_fresh`` rewrites them when
they are older than ``STALE_AFTER`` or missing) and ``index_values``; the
holdings and allocation read the holdings themselves. Nothing here reaches an
external source.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.core.config import get_settings
from app.models.asset import Asset
from app.models.asset_income import AssetIncome
from app.models.market_data import MarketPrice
from app.models.portfolio_snapshot import TOTAL_SCOPE, PortfolioSnapshot
from app.models.workspace import Workspace
from app.schemas.investments import (
    AllocationRead,
    AllocationSlice,
    EvolutionPoint,
    EvolutionRead,
    HoldingClass,
    HoldingRow,
    HoldingsRead,
    IncomeByAsset,
    IncomeMonth,
    IncomeRead,
    InvestmentsSummary,
    MonthlyReturnsRead,
    MonthlyReturnsYear,
    ReturnsPoint,
    ReturnsRead,
)
from app.services import asset_service, index_service, portfolio_snapshot_service
from app.services.investment_classes import ASSET_CLASSES, asset_class, is_investment, market_symbol

ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")
STALE_AFTER = timedelta(minutes=10)
MAX_POINTS = 600


def _scope(group_id: Optional[uuid.UUID]) -> str:
    return str(group_id) if group_id else TOTAL_SCOPE


async def ensure_fresh(session: AsyncSession, workspace_id: uuid.UUID, *, force: bool = False) -> int:
    """Rewrite the workspace's snapshots when missing, from an earlier day or stale.

    Concurrent requests queue on the workspace row, and the one that waited
    finds the snapshots fresh and returns.
    """

    async def is_fresh() -> bool:
        latest = (
            await session.execute(
                select(func.max(PortfolioSnapshot.created_at), func.max(PortfolioSnapshot.date)).where(
                    PortfolioSnapshot.workspace_id == workspace_id
                )
            )
        ).one()
        created, last_day = latest
        if created is None:
            return False
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return last_day >= app_today() and datetime.now(timezone.utc) - created < STALE_AFTER

    if not force and await is_fresh():
        return 0
    await session.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
    if not force and await is_fresh():
        await session.commit()
        return 0
    return await portfolio_snapshot_service.rebuild(session, workspace_id)


async def _rows(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    scope: str,
    currency: str,
    end: Optional[date] = None,
) -> list[PortfolioSnapshot]:
    query = (
        select(PortfolioSnapshot)
        .where(
            PortfolioSnapshot.workspace_id == workspace_id,
            PortfolioSnapshot.scope == scope,
            PortfolioSnapshot.currency == currency,
        )
        .order_by(PortfolioSnapshot.date)
    )
    if end is not None:
        query = query.where(PortfolioSnapshot.date <= end)
    return list((await session.execute(query)).scalars())


def _split_at(rows: list[PortfolioSnapshot], start: Optional[date]) -> tuple[Optional[PortfolioSnapshot], list[PortfolioSnapshot]]:
    """The last row before ``start`` (the base) and the rows from ``start`` on."""
    if start is None:
        return None, rows
    base = None
    inside: list[PortfolioSnapshot] = []
    for row in rows:
        if row.date < start:
            base = row
        else:
            inside.append(row)
    return base, inside


async def _available_currencies(session: AsyncSession, workspace_id: uuid.UUID) -> list[str]:
    found = set(
        (
            await session.execute(
                select(PortfolioSnapshot.currency)
                .where(PortfolioSnapshot.workspace_id == workspace_id, PortfolioSnapshot.scope == TOTAL_SCOPE)
                .distinct()
            )
        ).scalars()
    )
    return [c for c in portfolio_snapshot_service.SNAPSHOT_CURRENCIES if c in found]


async def _investment_assets(
    session: AsyncSession, workspace_id: uuid.UUID, group_id: Optional[uuid.UUID]
) -> list[Asset]:
    query = select(Asset).where(Asset.workspace_id == workspace_id, Asset.is_archived.is_(False))
    if group_id is not None:
        query = query.where(Asset.group_id == group_id)
    return [a for a in (await session.execute(query)).scalars() if is_investment(a)]


async def summary(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
) -> InvestmentsSummary:
    settings = get_settings()
    rows = await _rows(session, workspace_id, _scope(group_id), currency, end)
    out = InvestmentsSummary(
        currency=currency,
        available_currencies=await _available_currencies(session, workspace_id),
        market_history_enabled=settings.market_history_enabled,
        fx_ptax_enabled=settings.fx_ptax_enabled,
    )
    assets = await _investment_assets(session, workspace_id, group_id)
    symbols = sorted({s for a in assets if (s := market_symbol(a))})
    if symbols:
        have = set(
            (
                await session.execute(
                    select(MarketPrice.symbol).where(MarketPrice.symbol.in_(symbols)).distinct()
                )
            ).scalars()
        )
        out.missing_history = [s for s in symbols if s not in have]
    if not rows:
        return out
    last = rows[-1]
    out.as_of = last.date
    out.first_date = rows[0].date
    out.market_value = last.market_value
    out.invested = last.invested
    out.gain = last.market_value - last.invested
    out.gain_pct = float(out.gain / last.invested) if last.invested > 0 else None
    base, inside = _split_at(rows, start)
    if inside:
        base_quota = base.quota if base is not None else ONE
        out.period_start = start or rows[0].date
        out.period_return = float(inside[-1].quota / base_quota - ONE) if base_quota > 0 else None
        base_value = base.market_value if base is not None else ZERO
        flows = sum((r.net_flow for r in inside), ZERO)
        out.period_gain = inside[-1].market_value - base_value - flows
        out.income_period = sum((r.income for r in inside), ZERO)
    year_ago = last.date - timedelta(days=365)
    out.income_12m = sum((r.income for r in rows if r.date > year_ago), ZERO)
    return out


async def evolution(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    granularity: str = "month",
) -> EvolutionRead:
    rows = await _rows(session, workspace_id, _scope(group_id), currency, end)
    _, inside = _split_at(rows, start)
    picked: list[PortfolioSnapshot] = []
    if granularity == "month":
        by_month: dict[tuple[int, int], PortfolioSnapshot] = {}
        for row in inside:
            by_month[(row.date.year, row.date.month)] = row
        picked = [by_month[k] for k in sorted(by_month)]
    else:
        step = max(1, len(inside) // MAX_POINTS)
        picked = inside[::step]
        if inside and picked[-1] is not inside[-1]:
            picked.append(inside[-1])
    return EvolutionRead(
        currency=currency,
        granularity=granularity,
        points=[
            EvolutionPoint(
                date=r.date, invested=r.invested, market_value=r.market_value, gain=r.market_value - r.invested
            )
            for r in picked
        ],
    )


async def _index_factors(
    session: AsyncSession,
    code: str,
    dates: list[date],
    currency: str,
    rates: portfolio_snapshot_service.RateBook,
) -> list[Optional[Decimal]]:
    """Growth factor of an index in ``currency`` on each date, relative to ``dates[0]``."""
    index_currency = index_service.COMPARABLE[code]
    if code == "USD":
        factors: list[Optional[Decimal]] = [ONE for _ in dates]
    else:
        observations = await index_service.load_series(session, code, dates[0], dates[-1])
        if not observations:
            return [None for _ in dates]
        factors = index_service.factor_series(code, observations, dates)
    if index_currency == currency:
        return factors
    base = rates.convert(ONE, index_currency, currency, dates[0])
    if not base:
        return [None for _ in dates]
    out: list[Optional[Decimal]] = []
    for day, factor in zip(dates, factors):
        conv = rates.convert(ONE, index_currency, currency, day)
        out.append(None if factor is None or conv is None else factor * conv / base)
    return out


async def returns(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    indices: Optional[Iterable[str]] = None,
) -> ReturnsRead:
    rows = await _rows(session, workspace_id, _scope(group_id), currency, end)
    base, inside = _split_at(rows, start)
    codes = [c for c in (indices or index_service.COMPARABLE) if c in index_service.COMPARABLE]
    if not inside:
        return ReturnsRead(currency=currency, start=start, end=end, points=[], totals={}, available_indices=[])
    step = max(1, len(inside) // MAX_POINTS)
    picked = inside[::step]
    if picked[-1] is not inside[-1]:
        picked.append(inside[-1])
    base_quota = base.quota if base is not None else ONE
    base_date = base.date if base is not None else inside[0].date - timedelta(days=1)
    dates = [base_date] + [r.date for r in picked]
    rates = await portfolio_snapshot_service.rate_book(session, {"BRL", "USD"}, base_date, dates[-1])
    index_values: dict[str, list[Optional[Decimal]]] = {}
    for code in codes:
        index_values[code] = await _index_factors(session, code, dates, currency, rates)
    available = [c for c in codes if any(v is not None for v in index_values[c][1:])]
    points = []
    for i, row in enumerate(picked, start=1):
        points.append(
            ReturnsPoint(
                date=row.date,
                portfolio=float(row.quota / base_quota - ONE) if base_quota > 0 else None,
                indices={
                    c: (None if (v := index_values[c][i]) is None else float(v - ONE)) for c in available
                },
            )
        )
    totals: dict[str, Optional[float]] = {"portfolio": points[-1].portfolio}
    for code in available:
        totals[code] = points[-1].indices.get(code)
    return ReturnsRead(
        currency=currency,
        start=start or inside[0].date,
        end=picked[-1].date,
        points=points,
        totals=totals,
        available_indices=available,
    )


async def monthly_returns(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    group_id: Optional[uuid.UUID] = None,
) -> MonthlyReturnsRead:
    rows = await _rows(session, workspace_id, _scope(group_id), currency)
    if not rows:
        return MonthlyReturnsRead(currency=currency, years=[])
    month_end: dict[tuple[int, int], PortfolioSnapshot] = {}
    for row in rows:
        month_end[(row.date.year, row.date.month)] = row
    keys = sorted(month_end)
    base_date = rows[0].date - timedelta(days=1)
    dates = [base_date] + [month_end[k].date for k in keys]
    rates = await portfolio_snapshot_service.rate_book(session, {"BRL", "USD"}, base_date, dates[-1])
    cdi = await _index_factors(session, "CDI", dates, currency, rates)
    by_year: dict[int, MonthlyReturnsYear] = {}
    prev_quota = ONE
    prev_cdi: Optional[Decimal] = ONE
    for i, key in enumerate(keys, start=1):
        year, month = key
        entry = by_year.setdefault(
            year, MonthlyReturnsYear(year=year, months=[None] * 12, cdi_months=[None] * 12)
        )
        quota = month_end[key].quota
        entry.months[month - 1] = float(quota / prev_quota - ONE) if prev_quota > 0 else None
        entry.accumulated = float(quota - ONE)
        prev_quota = quota
        factor = cdi[i]
        if factor is not None and prev_cdi is not None:
            entry.cdi_months[month - 1] = float(factor / prev_cdi - ONE)
        prev_cdi = factor if factor is not None else prev_cdi
    for entry in by_year.values():
        acc, cdi_acc = 1.0, 1.0
        cdi_seen = False
        for value in entry.months:
            if value is not None:
                acc *= 1 + value
        for value in entry.cdi_months:
            if value is not None:
                cdi_acc *= 1 + value
                cdi_seen = True
        entry.year_return = acc - 1
        entry.cdi_year = cdi_acc - 1 if cdi_seen else None
    return MonthlyReturnsRead(currency=currency, years=[by_year[y] for y in sorted(by_year, reverse=True)])


async def _incomes_by_asset(
    session: AsyncSession, asset_ids: list[uuid.UUID], since: date
) -> dict[uuid.UUID, Decimal]:
    if not asset_ids:
        return {}
    rows = await session.execute(
        select(AssetIncome.asset_id, func.sum(AssetIncome.amount))
        .where(
            AssetIncome.asset_id.in_(asset_ids),
            AssetIncome.dismissed.is_(False),
            AssetIncome.pay_date > since,
            AssetIncome.pay_date <= app_today(),
        )
        .group_by(AssetIncome.asset_id)
    )
    return {aid: Decimal(total or 0) for aid, total in rows.all()}


async def _last_two_closes(session: AsyncSession, symbols: list[str]) -> dict[str, tuple[Decimal, Optional[Decimal]]]:
    out: dict[str, tuple[Decimal, Optional[Decimal]]] = {}
    if not symbols:
        return out
    since = app_today() - timedelta(days=15)
    rows = await session.execute(
        select(MarketPrice.symbol, MarketPrice.date, MarketPrice.close)
        .where(MarketPrice.symbol.in_(symbols), MarketPrice.date >= since)
        .order_by(MarketPrice.symbol, MarketPrice.date)
    )
    closes: dict[str, list[Decimal]] = defaultdict(list)
    for symbol, _, close in rows.all():
        closes[symbol].append(Decimal(close))
    for symbol, values in closes.items():
        out[symbol] = (values[-1], values[-2] if len(values) > 1 else None)
    return out


async def holdings(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    group_id: Optional[uuid.UUID] = None,
) -> HoldingsRead:
    today = app_today()
    assets = {a.id: a for a in await _investment_assets(session, workspace_id, group_id)}
    reads = [r for r in await asset_service.get_assets(session, workspace_id) if r.id in assets]
    rates = await portfolio_snapshot_service.rate_book(
        session, {a.currency for a in assets.values()} | {currency}, today, today
    )
    income = await _incomes_by_asset(session, list(assets), today - timedelta(days=365))
    symbols = sorted({s for a in assets.values() if (s := market_symbol(a))})
    closes = await _last_two_closes(session, symbols)
    rows: list[HoldingRow] = []
    for read in reads:
        asset = assets[read.id]
        if read.sell_date is not None:
            continue
        native = Decimal(str(read.current_value or 0))
        if native <= 0:
            continue
        value = rates.convert(native, asset.currency, currency, today)
        if value is None:
            continue
        symbol = market_symbol(asset)
        units = Decimal(str(read.units)) if read.units else None
        invested_native: Optional[Decimal] = None
        if read.total_invested is not None:
            invested_native = Decimal(str(read.total_invested))
        elif read.purchase_price is not None:
            invested_native = Decimal(str(read.purchase_price))
        invested = None if invested_native is None else rates.convert(invested_native, asset.currency, currency, today)
        gain = None if invested is None else value - invested
        price: Optional[Decimal] = Decimal(str(read.last_price)) if read.last_price else None
        day_change = None
        if symbol and symbol in closes:
            last, prev = closes[symbol]
            price = price or last
            if prev:
                day_change = float(last / prev - ONE)
        if price is None and units:
            price = native / units
        income_native = income.get(asset.id, ZERO)
        rows.append(
            HoldingRow(
                asset_id=asset.id,
                name=asset.name,
                ticker=asset.ticker or (symbol[:-3] if symbol and symbol.endswith(".SA") else symbol),
                symbol=symbol,
                logo_url=asset.logo_url,
                asset_class=asset_class(asset),
                currency=asset.currency,
                quantity=units,
                average_price=Decimal(str(read.average_price)) if read.average_price is not None else None,
                current_price=price,
                value_native=native,
                value=value.quantize(CENT),
                invested=None if invested is None else invested.quantize(CENT),
                gain=None if gain is None else gain.quantize(CENT),
                gain_pct=float(gain / invested) if gain is not None and invested else None,
                day_change_pct=day_change,
                weight=0.0,
                weight_in_class=0.0,
                income_12m=(rates.convert(income_native, asset.currency, currency, today) or ZERO).quantize(CENT),
                synced=asset.connection_id is not None,
            )
        )
    total = sum((r.value for r in rows), ZERO)
    classes: list[HoldingClass] = []
    for cls in ASSET_CLASSES:
        members = sorted((r for r in rows if r.asset_class == cls), key=lambda r: r.value, reverse=True)
        if not members:
            continue
        class_total = sum((r.value for r in members), ZERO)
        for r in members:
            r.weight = float(r.value / total) if total else 0.0
            r.weight_in_class = float(r.value / class_total) if class_total else 0.0
        known = [r for r in members if r.invested is not None]
        class_invested = sum((r.invested for r in known), ZERO) if known else None  # type: ignore[misc]
        class_gain = sum((r.gain for r in known), ZERO) if known else None  # type: ignore[misc]
        classes.append(
            HoldingClass(
                asset_class=cls,
                value=class_total,
                invested=class_invested,
                gain=class_gain,
                weight=float(class_total / total) if total else 0.0,
                holdings=members,
            )
        )
    return HoldingsRead(currency=currency, total=total, classes=classes)


async def allocation(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    group_id: Optional[uuid.UUID] = None,
) -> AllocationRead:
    data = await holdings(session, workspace_id, currency, group_id=group_id)
    by_class = [
        AllocationSlice(key=c.asset_class, label=c.asset_class, asset_class=c.asset_class, value=c.value, weight=c.weight)
        for c in sorted(data.classes, key=lambda c: c.value, reverse=True)
    ]
    by_asset = sorted(
        (
            AllocationSlice(
                key=str(h.asset_id), label=h.ticker or h.name, asset_class=h.asset_class, value=h.value, weight=h.weight
            )
            for c in data.classes
            for h in c.holdings
        ),
        key=lambda s: s.value,
        reverse=True,
    )
    return AllocationRead(currency=currency, total=data.total, by_class=by_class, by_asset=by_asset)


async def income(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    currency: str,
    *,
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
) -> IncomeRead:
    today = app_today()
    assets = {a.id: a for a in await _investment_assets(session, workspace_id, group_id)}
    query = select(AssetIncome).where(
        AssetIncome.workspace_id == workspace_id, AssetIncome.dismissed.is_(False)
    )
    if assets:
        query = query.where(AssetIncome.asset_id.in_(list(assets)))
    else:
        return IncomeRead(
            currency=currency, months=[], by_asset=[], total_period=ZERO, total_12m=ZERO, upcoming_total=ZERO
        )
    rows = list((await session.execute(query.order_by(AssetIncome.pay_date))).scalars())
    first = min((r.pay_date for r in rows), default=today)
    rates = await portfolio_snapshot_service.rate_book(
        session, {r.currency for r in rows} | {currency}, first, max(today, max((r.pay_date for r in rows), default=today))
    )
    months: dict[str, IncomeMonth] = {}
    per_asset_period: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    per_asset_12m: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    per_asset_12m_native: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    total_period = total_12m = upcoming_total = ZERO
    year_ago = today - timedelta(days=365)
    for row in rows:
        amount = rates.convert(Decimal(row.amount), row.currency, currency, row.pay_date)
        if amount is None:
            continue
        if year_ago < row.pay_date <= today:
            total_12m += amount
            per_asset_12m[row.asset_id] += amount
            per_asset_12m_native[row.asset_id] += Decimal(row.amount)
        if row.pay_date > today:
            upcoming_total += amount
        if (start and row.pay_date < start) or (end and row.pay_date > end):
            continue
        key = f"{row.pay_date.year:04d}-{row.pay_date.month:02d}"
        month = months.setdefault(key, IncomeMonth(month=key, received=ZERO, upcoming=ZERO, by_kind={}))
        if row.pay_date > today:
            month.upcoming += amount
        else:
            month.received += amount
        month.by_kind[row.kind] = month.by_kind.get(row.kind, ZERO) + amount
        per_asset_period[row.asset_id] += amount
        total_period += amount
    by_asset: list[IncomeByAsset] = []
    for asset_id in set(per_asset_period) | set(per_asset_12m):
        asset = assets.get(asset_id)
        if asset is None:
            continue
        cost = Decimal(asset.purchase_price) if asset.purchase_price else None
        yoc = float(per_asset_12m_native[asset_id] / cost) if cost and cost > 0 else None
        symbol = market_symbol(asset)
        by_asset.append(
            IncomeByAsset(
                asset_id=asset_id,
                name=asset.name,
                ticker=asset.ticker or (symbol[:-3] if symbol and symbol.endswith(".SA") else symbol),
                asset_class=asset_class(asset),
                total=per_asset_period.get(asset_id, ZERO).quantize(CENT),
                last_12m=per_asset_12m.get(asset_id, ZERO).quantize(CENT),
                yield_on_cost=yoc,
            )
        )
    by_asset.sort(key=lambda r: r.total, reverse=True)
    return IncomeRead(
        currency=currency,
        months=[months[k] for k in sorted(months)],
        by_asset=by_asset,
        total_period=total_period.quantize(CENT),
        total_12m=total_12m.quantize(CENT),
        upcoming_total=upcoming_total.quantize(CENT),
    )

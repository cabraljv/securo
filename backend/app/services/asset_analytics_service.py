"""The asset page (fork): one holding's position, price history, returns, proventos and fundamentals.

Reads only what the jobs stored (``market_prices``, ``market_dividends``,
``market_fundamentals``) and the workspace's own ledger, valuations and
proventos; it never reaches a market source.
"""

from __future__ import annotations

import math
import uuid
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.models.asset import Asset
from app.models.asset_group import AssetGroup
from app.models.asset_income import AssetIncome
from app.models.asset_transaction import AssetTransaction
from app.models.asset_value import AssetValue
from app.models.market_data import MarketDividend, MarketFundamentals, MarketPrice
from app.schemas.investments import (
    AssetAnalyticsRead,
    AssetRisk,
    AssetTradePoint,
    DividendEventRead,
    DividendYear,
    PositionPoint,
    PricePoint,
)
from app.services import asset_service, asset_transaction_service, income_service, investments_service
from app.services.investment_classes import asset_class, market_symbol
from app.services.portfolio_snapshot_service import uses_ledger

ZERO = Decimal("0")
CENT = Decimal("0.01")
DIVIDEND_YEARS = 6
RETURN_PERIODS = {"1m": 30, "3m": 91, "6m": 182, "12m": 365}


class _Closes:
    """A symbol's closes, read as "the last close on or before a day"."""

    def __init__(self, rows: list[tuple[date, Decimal]]):
        self.dates = [d for d, _ in rows]
        self.values = [c for _, c in rows]

    def on(self, day: date) -> Optional[Decimal]:
        i = bisect_right(self.dates, day)
        return self.values[i - 1] if i else None

    def __bool__(self) -> bool:
        return bool(self.dates)


def _ticker(asset: Asset, symbol: Optional[str]) -> Optional[str]:
    if asset.ticker and not asset.ticker.upper().startswith("TD:"):
        return asset.ticker
    if symbol and symbol.endswith(".SA"):
        return symbol[:-3]
    return None if symbol and symbol.startswith("TD:") else symbol


def _price_returns(closes: _Closes, today: date, first_trade: Optional[date]) -> dict[str, Optional[float]]:
    out: dict[str, Optional[float]] = {}
    if not closes:
        return out
    last_day = closes.dates[-1]
    last = closes.values[-1]

    def since(day: date) -> Optional[float]:
        if day < closes.dates[0]:
            return None
        base = closes.on(day)
        return float(last / base - 1) if base else None

    for key, days in RETURN_PERIODS.items():
        out[key] = since(last_day - timedelta(days=days))
    out["ytd"] = since(date(today.year - 1, 12, 31))
    out["since_first_trade"] = since(first_trade) if first_trade else None
    return out


def _risk(closes: _Closes) -> AssetRisk:
    if not closes:
        return AssetRisk()
    start = closes.dates[-1] - timedelta(days=365)
    window = [c for d, c in zip(closes.dates, closes.values) if d >= start]
    if len(window) < 2:
        return AssetRisk()
    logs = [math.log(float(b / a)) for a, b in zip(window, window[1:]) if a > 0 and b > 0]
    vol = None
    if len(logs) > 1:
        mean = sum(logs) / len(logs)
        vol = math.sqrt(sum((x - mean) ** 2 for x in logs) / (len(logs) - 1)) * math.sqrt(252)
    peak, drawdown = window[0], 0.0
    for close in window:
        peak = max(peak, close)
        drawdown = min(drawdown, float(close / peak - 1))
    return AssetRisk(volatility_12m=vol, max_drawdown_12m=drawdown, high_52w=max(window), low_52w=min(window))


def _ledger_position(trades: list[AssetTransaction], closes: _Closes, today: date) -> list[PositionPoint]:
    """Daily value (units x close) and cost of the units held, average-cost method."""
    if not trades:
        return []
    ordered = sorted(trades, key=lambda t: (t.date, 0 if t.kind == "split" else 1, t.created_at.timestamp() if t.created_at else 0.0))
    by_day: dict[date, list[AssetTransaction]] = defaultdict(list)
    for tx in ordered:
        by_day[tx.date].append(tx)
    qty = cost = ZERO
    last_price: Optional[Decimal] = None
    out: list[PositionPoint] = []
    day = ordered[0].date
    while day <= today:
        for tx in by_day.get(day, ()):
            q, p = Decimal(tx.quantity or 0), Decimal(tx.price or 0)
            if tx.kind == "buy":
                qty += q
                cost += q * p + Decimal(tx.fee or 0)
                last_price = p
            elif tx.kind == "sell" and qty > 0:
                sold = min(q, qty)
                cost -= cost * sold / qty
                qty -= sold
                last_price = p
            elif tx.kind == "split" and tx.old_units and tx.new_units:
                qty = asset_service.split_units(
                    qty, tx.old_units, tx.new_units, legacy_precision=bool(tx.legacy_quantity_precision)
                )
        price = closes.on(day) or last_price
        out.append(PositionPoint(date=day, value=(qty * (price or ZERO)).quantize(CENT), invested=cost.quantize(CENT)))
        day += timedelta(days=1)
    return out


def _valuation_position(values: list[AssetValue], asset: Asset, today: date) -> list[PositionPoint]:
    by_date: dict[date, Decimal] = {}
    for row in values:
        by_date[row.date] = Decimal(row.amount)
    if not by_date:
        return []
    out: list[PositionPoint] = []
    dates = sorted(by_date)
    end = min(today, asset.sell_date) if asset.sell_date else today
    day, i, current = dates[0], 0, ZERO
    while day <= end:
        while i < len(dates) and dates[i] <= day:
            current = by_date[dates[i]]
            i += 1
        out.append(PositionPoint(date=day, value=(ZERO if asset.sell_date and day >= asset.sell_date else current).quantize(CENT)))
        day += timedelta(days=1)
    return out


def _dividends(
    events: list[MarketDividend], closes: _Closes, today: date
) -> tuple[Optional[float], Optional[Decimal], list[DividendYear]]:
    if not events:
        return None, None, []
    last = closes.values[-1] if closes else None
    cutoff = today - timedelta(days=365)
    per_share_12m = sum((Decimal(e.amount) for e in events if e.ex_date > cutoff), ZERO)
    dy = float(per_share_12m / last) if last and per_share_12m else (0.0 if last else None)
    by_year: dict[int, Decimal] = defaultdict(Decimal)
    for e in events:
        by_year[e.ex_date.year] += Decimal(e.amount)
    years = []
    for year in sorted(by_year)[-DIVIDEND_YEARS:]:
        close = closes.on(min(date(year, 12, 31), today)) if closes else None
        years.append(
            DividendYear(
                year=year,
                per_share=by_year[year].quantize(Decimal("0.00000001")),
                yield_pct=float(by_year[year] / close) if close else None,
            )
        )
    return dy, per_share_12m, years


async def analytics(
    session: AsyncSession, workspace_id: uuid.UUID, asset_id: uuid.UUID, currency: str = "BRL"
) -> AssetAnalyticsRead:
    asset = (
        await session.execute(select(Asset).where(Asset.id == asset_id, Asset.workspace_id == workspace_id))
    ).scalar_one_or_none()
    read = await asset_service.get_asset(session, asset_id, workspace_id) if asset else None
    if asset is None or read is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    today = app_today()
    symbol = market_symbol(asset)
    meta = asset.external_metadata if isinstance(asset.external_metadata, dict) else {}

    trades = list(
        (
            await session.execute(
                select(AssetTransaction).where(AssetTransaction.asset_id == asset.id).order_by(AssetTransaction.date)
            )
        ).scalars()
    )
    closes = _Closes([])
    events: list[MarketDividend] = []
    fundamentals: Optional[MarketFundamentals] = None
    if symbol:
        closes = _Closes(
            [
                (d, Decimal(c))
                for d, c in (
                    await session.execute(
                        select(MarketPrice.date, MarketPrice.close)
                        .where(MarketPrice.symbol == symbol)
                        .order_by(MarketPrice.date)
                    )
                ).all()
            ]
        )
        events = list(
            (
                await session.execute(
                    select(MarketDividend).where(MarketDividend.symbol == symbol).order_by(MarketDividend.ex_date)
                )
            ).scalars()
        )
        fundamentals = (
            await session.execute(select(MarketFundamentals).where(MarketFundamentals.symbol == symbol))
        ).scalar_one_or_none()

    ledger = uses_ledger(asset, trades)
    if ledger:
        position = _ledger_position([t for t in trades if t.kind in ("buy", "sell", "split")], closes, today)
    else:
        values = list(
            (
                await session.execute(
                    select(AssetValue).where(AssetValue.asset_id == asset.id).order_by(AssetValue.date, AssetValue.id)
                )
            ).scalars()
        )
        position = _valuation_position(values, asset, today)

    buys = [t for t in trades if t.kind == "buy"]
    first_trade = buys[0].date if buys else (position[0].date if position else None)
    # Only a ledger that adds up to the position states what was paid for it.
    total_bought = (
        sum((Decimal(t.quantity) * Decimal(t.price) + Decimal(t.fee or 0) for t in buys), ZERO) or None
        if ledger
        else None
    )

    income_rows = await income_service.list_incomes(session, workspace_id, asset_id=asset.id)
    received = [r for r in income_rows if r.pay_date <= today]
    income_received = sum((Decimal(r.amount) for r in received), ZERO)
    income_gross = sum((Decimal(r.gross_amount) for r in received), ZERO)
    income_12m = sum((Decimal(r.amount) for r in received if r.pay_date > today - timedelta(days=365)), ZERO)
    income_upcoming = sum((Decimal(r.amount) for r in income_rows if r.pay_date > today), ZERO)

    holding = None
    closed = asset.sell_date is not None or (read.units is not None and read.units <= 0)
    if not closed and not asset.is_archived:
        table = await investments_service.holdings(session, workspace_id, currency)
        holding = next((h for cls in table.classes for h in cls.holdings if h.asset_id == asset.id), None)

    value = Decimal(str(read.current_value)) if read.current_value is not None and not closed else None
    invested: Optional[Decimal] = None
    if not closed:
        if read.total_invested is not None:
            invested = Decimal(str(read.total_invested))
        elif read.purchase_price is not None:
            invested = Decimal(str(read.purchase_price))
    gain = value - invested if value is not None and invested is not None else None
    realized = Decimal(str(read.realized_gain)) if read.realized_gain is not None else None
    total_return = None
    if gain is not None or realized is not None or income_received:
        total_return = (gain or ZERO) + (realized or ZERO) + income_received
    current_price = holding.current_price if holding else (closes.values[-1] if closes else None)
    if current_price is None and read.last_price:
        current_price = Decimal(str(read.last_price))
    dy, per_share_12m, years = _dividends(events, closes, today)

    wallet = None
    if asset.group_id:
        group = await session.get(AssetGroup, asset.group_id)
        wallet = group.name if group else None

    return AssetAnalyticsRead(
        asset_id=asset.id,
        name=asset.name,
        ticker=_ticker(asset, symbol),
        symbol=symbol,
        asset_class=asset_class(asset),
        currency=asset.currency,
        display_currency=currency,
        logo_url=asset.logo_url,
        synced=asset.connection_id is not None,
        is_archived=asset.is_archived,
        # Fork: the asset page offers buy/sell where the API takes them by hand.
        can_trade=not asset.is_archived and asset_transaction_service.accepts_hand_trades(asset),
        closed=closed,
        sell_date=asset.sell_date,
        maturity_date=asset.maturity_date,
        issuer=meta.get("issuer"),
        rate=(str(meta["rate"]) + ("% " + str(meta["rateType"]) if meta.get("rateType") else "")) if meta.get("rate") else None,
        wallet=wallet,
        quantity=Decimal(str(read.units)) if read.units is not None and not closed else None,
        average_price=Decimal(str(read.average_price)) if read.average_price is not None else None,
        current_price=current_price,
        price_date=closes.dates[-1] if closes else None,
        day_change_pct=holding.day_change_pct if holding else None,
        value=value.quantize(CENT) if value is not None else None,
        value_display=holding.value if holding else None,
        weight=holding.weight if holding else None,
        invested=invested.quantize(CENT) if invested is not None else None,
        gain=gain.quantize(CENT) if gain is not None else None,
        gain_pct=float(gain / invested) if gain is not None and invested else None,
        realized_gain=realized,
        total_bought=total_bought.quantize(CENT) if total_bought else None,
        total_return=total_return.quantize(CENT) if total_return is not None else None,
        total_return_pct=float(total_return / total_bought) if total_return is not None and total_bought else None,
        first_trade_date=first_trade,
        holding_days=(today - first_trade).days if first_trade else None,
        income_received=income_received.quantize(CENT),
        income_received_gross=income_gross.quantize(CENT),
        income_12m=income_12m.quantize(CENT),
        income_upcoming=income_upcoming.quantize(CENT),
        yield_on_cost_12m=float(income_12m / invested) if invested and income_12m else None,
        dy_12m=dy,
        dividends_per_share_12m=per_share_12m,
        dividend_years=years,
        dividend_events=[
            DividendEventRead(ex_date=e.ex_date, amount=Decimal(e.amount))
            for e in events
            if e.ex_date > today - timedelta(days=365 * DIVIDEND_YEARS)
        ],
        price_returns=_price_returns(closes, today, first_trade),
        risk=_risk(closes),
        prices=[PricePoint(date=d, close=c) for d, c in zip(closes.dates, closes.values)],
        position=position,
        trades=[
            AssetTradePoint(
                date=t.date,
                kind=t.kind,
                quantity=Decimal(t.quantity) if t.kind != "split" else None,
                price=Decimal(t.price) if t.kind != "split" else None,
                total=(Decimal(t.quantity) * Decimal(t.price)).quantize(CENT) if t.kind != "split" else None,
                old_units=t.old_units,
                new_units=t.new_units,
                source=t.source,
                notes=t.notes,
            )
            for t in trades
        ],
        incomes=sorted(income_rows, key=lambda r: r.pay_date, reverse=True),
        fundamentals=fundamentals.data if fundamentals and fundamentals.data else None,
        fundamentals_as_of=fundamentals.as_of if fundamentals else None,
    )

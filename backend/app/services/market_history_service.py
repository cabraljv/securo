"""Daily closes and dividends of the symbols held in any workspace (fork).

``market_prices`` and ``market_dividends`` are public market data shared by
every workspace: a symbol two workspaces hold is fetched and stored once.
Filled by the daily ``refresh_market_history`` job (``MARKET_HISTORY_ENABLED``)
and by a backfill when a holding appears; read by the snapshot engine and the
dividend detection. Screens never call the sources.
"""

from __future__ import annotations

import asyncio
import logging
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.core.config import get_settings
from app.models.asset import Asset
from app.models.asset_transaction import AssetTransaction
from app.models.asset_value import AssetValue
from app.models.market_data import MarketDividend, MarketFundamentals, MarketPrice
from app.providers import market_history
from app.providers.tesouro_direto import (
    TesouroDiretoProvider,
    is_tesouro_symbol,
    tesouro_symbol_for,
)
from app.services.investment_classes import is_investment, market_symbol

logger = logging.getLogger(__name__)

# How far back a backfill goes when nothing says when the holding started
DEFAULT_BACKFILL_DAYS = 365
# Never further back than this
MAX_BACKFILL_YEARS = 15
# A refresh re-reads a few days, so a late correction from the source lands
REFRESH_OVERLAP_DAYS = 5


def enabled() -> bool:
    return get_settings().market_history_enabled


async def held_symbols(session: AsyncSession) -> dict[str, date]:
    """Every symbol held in any workspace, with the earliest date it matters from."""
    assets = list((await session.execute(select(Asset).where(Asset.is_archived.is_(False)))).scalars())
    by_symbol: dict[str, list[Asset]] = defaultdict(list)
    for asset in assets:
        if not is_investment(asset):
            continue
        symbol = market_symbol(asset)
        if symbol:
            by_symbol[symbol].append(asset)
    if not by_symbol:
        return {}
    ids = [a.id for group in by_symbol.values() for a in group]
    first_tx = dict(
        (
            await session.execute(
                select(AssetTransaction.asset_id, func.min(AssetTransaction.date))
                .where(AssetTransaction.asset_id.in_(ids))
                .group_by(AssetTransaction.asset_id)
            )
        ).all()
    )
    first_value = dict(
        (
            await session.execute(
                select(AssetValue.asset_id, func.min(AssetValue.date))
                .where(AssetValue.asset_id.in_(ids))
                .group_by(AssetValue.asset_id)
            )
        ).all()
    )
    today = app_today()
    floor = date(today.year - MAX_BACKFILL_YEARS, 1, 1)
    out: dict[str, date] = {}
    for symbol, group in by_symbol.items():
        starts = [
            d
            for a in group
            for d in (first_tx.get(a.id), first_value.get(a.id), a.purchase_date)
            if d is not None
        ]
        start = min(starts) if starts else today - timedelta(days=DEFAULT_BACKFILL_DAYS)
        # A year before the first trade, so the price chart has context
        out[symbol] = max(floor, min(start, today - timedelta(days=DEFAULT_BACKFILL_DAYS)))
    return out


async def _upsert_closes(
    session: AsyncSession, symbol: str, currency: str, source: str, closes: Iterable[tuple[date, Decimal]]
) -> int:
    rows = dict(closes)
    if not rows:
        return 0
    existing = {
        p.date: p
        for p in (
            await session.execute(
                select(MarketPrice).where(
                    MarketPrice.symbol == symbol,
                    MarketPrice.date >= min(rows),
                    MarketPrice.date <= max(rows),
                )
            )
        ).scalars()
    }
    written = 0
    for day, close in rows.items():
        row = existing.get(day)
        if row is None:
            session.add(MarketPrice(symbol=symbol, date=day, close=close, currency=currency, source=source))
            written += 1
        elif row.close != close:
            row.close = close
            written += 1
    return written


async def _upsert_dividends(
    session: AsyncSession, symbol: str, currency: str, events: Iterable[market_history.DividendEvent]
) -> int:
    events = list(events)
    if not events:
        return 0
    existing = {
        d.ex_date: d
        for d in (
            await session.execute(select(MarketDividend).where(MarketDividend.symbol == symbol))
        ).scalars()
    }
    written = 0
    for event in events:
        row = existing.get(event.ex_date)
        if row is None:
            session.add(
                MarketDividend(
                    symbol=symbol, ex_date=event.ex_date, amount=event.amount,
                    currency=currency, source="yahoo",
                )
            )
            written += 1
        elif row.amount != event.amount:
            row.amount = event.amount
            written += 1
    return written


async def last_stored_date(session: AsyncSession, symbol: str) -> Optional[date]:
    return (
        await session.execute(select(func.max(MarketPrice.date)).where(MarketPrice.symbol == symbol))
    ).scalar_one_or_none()


async def first_stored_date(session: AsyncSession, symbol: str) -> Optional[date]:
    return (
        await session.execute(select(func.min(MarketPrice.date)).where(MarketPrice.symbol == symbol))
    ).scalar_one_or_none()


async def backfill_symbol(session: AsyncSession, symbol: str, since: date) -> int:
    """Store a Yahoo symbol's closes and dividends from ``since`` to today."""
    history = await market_history.yahoo_history(symbol, since, app_today())
    written = await _upsert_closes(
        session, symbol, history.currency, "yahoo", ((c.date, c.close) for c in history.closes)
    )
    written += await _upsert_dividends(session, symbol, history.currency, history.dividends)
    await session.flush()
    return written


async def _refresh_tesouro(session: AsyncSession, symbols: dict[str, date]) -> int:
    """Tesouro Direto: the official CSV already carries every day since issue."""
    provider = TesouroDiretoProvider()
    csv_text = await asyncio.to_thread(provider._download_csv)
    wanted = {s.upper(): since for s, since in symbols.items()}
    rows: dict[str, list[tuple[date, Decimal]]] = defaultdict(list)
    for quote in provider._iter_quotes(csv_text):
        symbol = tesouro_symbol_for(quote.title_type, quote.maturity_date).upper()
        since = wanted.get(symbol)
        if since is not None and quote.price_date >= since:
            rows[symbol].append((quote.price_date, quote.pu_base))
    written = 0
    for symbol, closes in rows.items():
        written += await _upsert_closes(session, symbol, "BRL", "tesouro", closes)
    return written


async def refresh_fundamentals(session: AsyncSession, symbols: Iterable[str]) -> dict[str, int]:
    """Store today's Yahoo fundamentals of each symbol, once a day.

    Tesouro bonds have none. A symbol Yahoo knows nothing about keeps an empty
    row, so the page can tell "no data" from "not fetched yet"; one failing
    never stops the rest, and the next run retries it.
    """
    stats = {"symbols": 0, "failed": 0}
    today = app_today()
    wanted = sorted({s.upper() for s in symbols if s and not is_tesouro_symbol(s)})
    if not wanted:
        return stats
    stored = {
        row.symbol: row
        for row in (
            await session.execute(select(MarketFundamentals).where(MarketFundamentals.symbol.in_(wanted)))
        ).scalars()
    }
    for symbol in wanted:
        row = stored.get(symbol)
        if row is not None and row.as_of >= today:
            continue
        try:
            data = await market_history.yahoo_fundamentals(symbol)
        except market_history.MarketHistoryError as exc:
            stats["failed"] += 1
            logger.warning("Fundamentals refresh failed for %s: %s", symbol, exc)
            continue
        if row is None:
            session.add(MarketFundamentals(symbol=symbol, as_of=today, data=data))
        else:
            row.as_of, row.data = today, data
        await session.commit()
        stats["symbols"] += 1
    return stats


async def refresh_symbols(session: AsyncSession, symbols: dict[str, date]) -> dict[str, int]:
    """Bring the symbols (from ``held_symbols``) up to date, backfilling new ones.

    One symbol failing never stops the rest; the next run retries it.
    """
    stats = {"symbols": 0, "rows": 0, "failed": 0}
    tesouro = {s: d for s, d in symbols.items() if is_tesouro_symbol(s)}
    if tesouro:
        try:
            stats["rows"] += await _refresh_tesouro(session, tesouro)
            stats["symbols"] += len(tesouro)
            await session.commit()
        except Exception as exc:  # noqa: BLE001 - next run retries
            await session.rollback()
            stats["failed"] += len(tesouro)
            logger.warning("Tesouro Direto history refresh failed: %s", exc)
    for symbol, wanted_from in sorted(symbols.items()):
        if is_tesouro_symbol(symbol):
            continue
        first = await first_stored_date(session, symbol)
        last = await last_stored_date(session, symbol)
        if first is None or last is None or first > wanted_from + timedelta(days=7):
            since = wanted_from
        else:
            since = last - timedelta(days=REFRESH_OVERLAP_DAYS)
        try:
            stats["rows"] += await backfill_symbol(session, symbol, since)
            stats["symbols"] += 1
            await session.commit()
        except Exception as exc:  # noqa: BLE001 - next run retries
            await session.rollback()
            stats["failed"] += 1
            logger.warning("Market history refresh failed for %s: %s", symbol, exc)
    return stats


class PriceBook:
    """Closes of many symbols, read as "the last close on or before a day"."""

    def __init__(self, closes: dict[str, list[tuple[date, Decimal]]]):
        self._dates = {s: [d for d, _ in rows] for s, rows in closes.items()}
        self._values = {s: [v for _, v in rows] for s, rows in closes.items()}

    def has(self, symbol: Optional[str]) -> bool:
        return bool(symbol) and bool(self._dates.get(symbol))

    def first_date(self, symbol: str) -> Optional[date]:
        dates = self._dates.get(symbol)
        return dates[0] if dates else None

    def on(self, symbol: Optional[str], day: date) -> Optional[Decimal]:
        if not symbol:
            return None
        dates = self._dates.get(symbol)
        if not dates:
            return None
        index = bisect_right(dates, day)
        if index == 0:
            return None
        return self._values[symbol][index - 1]


async def price_book(session: AsyncSession, symbols: Iterable[str], start: date) -> PriceBook:
    symbols = sorted({s for s in symbols if s})
    closes: dict[str, list[tuple[date, Decimal]]] = {s: [] for s in symbols}
    if symbols:
        # A close from before the start carries into it
        rows = await session.execute(
            select(MarketPrice.symbol, MarketPrice.date, MarketPrice.close)
            .where(MarketPrice.symbol.in_(symbols), MarketPrice.date >= start - timedelta(days=15))
            .order_by(MarketPrice.symbol, MarketPrice.date)
        )
        for symbol, day, close in rows.all():
            closes[symbol].append((day, Decimal(close)))
    return PriceBook(closes)


async def dividends_for(session: AsyncSession, symbols: Iterable[str]) -> dict[str, list[MarketDividend]]:
    symbols = sorted({s for s in symbols if s})
    out: dict[str, list[MarketDividend]] = {s: [] for s in symbols}
    if not symbols:
        return out
    rows = await session.execute(
        select(MarketDividend).where(MarketDividend.symbol.in_(symbols)).order_by(MarketDividend.ex_date)
    )
    for row in rows.scalars():
        out[row.symbol].append(row)
    return out

"""Index series for the investments tab: CDI, Selic, IPCA, Ibovespa, IFIX, S&P 500, dollar (fork).

Stored in ``index_values`` by the daily ``sync_indices`` job and read from
there by the screen, instead of being fetched again on every request. Every
index becomes a growth factor series on the portfolio's own dates, so the
chart compares like with like:

* CDI and Selic compound their daily rates;
* IPCA compounds each month's rate spread over the month's weekdays; a month
  without a published IPCA stays out;
* Ibovespa, IFIX and S&P 500 are points on the day over points at the start;
* the dollar is a series that is 1 in USD, so in BRL it reads as USD/BRL.
"""

from __future__ import annotations

import calendar
import logging
from bisect import bisect_right
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.core.config import get_settings
from app.models.fx_rate import FxRate
from app.models.market_data import INDEX_KINDS, IndexValue
from app.providers import market_history

logger = logging.getLogger(__name__)

# Index code → Yahoo symbol, for the indices quoted in points
YAHOO_INDEX_SYMBOLS = {"IBOV": "^BVSP", "IFIX": "IFIX.SA", "SPX": "^GSPC"}
SGS_INDEX_CODES = ("CDI", "SELIC", "IPCA")
# Comparison series the screen offers, and the currency each one is in
COMPARABLE = {
    "CDI": "BRL",
    "SELIC": "BRL",
    "IPCA": "BRL",
    "IBOV": "BRL",
    "IFIX": "BRL",
    "SPX": "USD",
    "USD": "USD",
}
# First date a sync goes back to
HISTORY_START = date(2010, 1, 1)
ONE = Decimal("1")
HUNDRED = Decimal("100")


async def _last_date(session: AsyncSession, code: str) -> Optional[date]:
    return (
        await session.execute(select(func.max(IndexValue.date)).where(IndexValue.index_code == code))
    ).scalar_one_or_none()


async def _upsert(session: AsyncSession, code: str, rows: list[tuple[date, Decimal]]) -> int:
    if not rows:
        return 0
    kind = INDEX_KINDS[code]
    existing = {
        v.date: v
        for v in (
            await session.execute(
                select(IndexValue).where(
                    IndexValue.index_code == code,
                    IndexValue.date >= min(d for d, _ in rows),
                )
            )
        ).scalars()
    }
    written = 0
    for day, value in rows:
        value = value.quantize(Decimal("0.0000000001"))
        row = existing.get(day)
        if row is None:
            session.add(IndexValue(index_code=code, date=day, value=value, kind=kind))
            written += 1
        elif row.value != value:
            row.value = value
            written += 1
    await session.flush()
    return written


def _since(last: Optional[date], overlap_days: int) -> date:
    return HISTORY_START if last is None else last - timedelta(days=overlap_days)


async def sync_index(session: AsyncSession, code: str) -> int:
    """Bring one index up to date in ``index_values``."""
    today = app_today()
    last = await _last_date(session, code)
    if code in SGS_INDEX_CODES:
        # IPCA is published about ten days into the next month
        since = _since(last, 70 if code == "IPCA" else 7)
        rows = await market_history.sgs_series(code, since, today)
        return await _upsert(session, code, rows)
    symbol = YAHOO_INDEX_SYMBOLS[code]
    since = _since(last, 7)
    history = await market_history.yahoo_history(symbol, since, today)
    return await _upsert(session, code, [(c.date, c.close) for c in history.closes])


async def sync_ptax(session: AsyncSession) -> int:
    """PTAX sell rate (BRL per USD) into ``index_values`` and ``fx_rates``.

    Into ``fx_rates`` only on the days that have no rate yet, so an Open
    Exchange Rates install keeps its own numbers and one without an app id
    still gets a daily dollar.
    """
    today = app_today()
    last = await _last_date(session, "USDBRL")
    rows = await market_history.sgs_series("USDBRL", _since(last, 7), today)
    written = await _upsert(session, "USDBRL", rows)
    if rows:
        have = set(
            (
                await session.execute(
                    select(FxRate.date).where(
                        FxRate.base_currency == "USD",
                        FxRate.quote_currency == "BRL",
                        FxRate.date >= rows[0][0],
                    )
                )
            ).scalars()
        )
        for day, rate in rows:
            if day not in have:
                session.add(
                    FxRate(base_currency="USD", quote_currency="BRL", date=day, rate=rate, source="bcb_ptax")
                )
        await session.flush()
    return written


async def sync_all(session: AsyncSession) -> dict[str, int]:
    """Every index whose switch is on; one failing never stops the others."""
    settings = get_settings()
    codes: list[str] = []
    if settings.market_history_enabled and settings.performance_benchmarks_enabled:
        codes += [*SGS_INDEX_CODES, *YAHOO_INDEX_SYMBOLS]
    stats: dict[str, int] = {}
    for code in codes:
        try:
            stats[code] = await sync_index(session, code)
            await session.commit()
        except Exception as exc:  # noqa: BLE001 - the next run retries
            await session.rollback()
            stats[code] = -1
            logger.warning("Index sync failed for %s: %s", code, exc)
    if settings.fx_ptax_enabled:
        try:
            stats["USDBRL"] = await sync_ptax(session)
            await session.commit()
        except Exception as exc:  # noqa: BLE001
            await session.rollback()
            stats["USDBRL"] = -1
            logger.warning("PTAX sync failed: %s", exc)
    return stats


async def load_series(session: AsyncSession, code: str, start: date, end: date) -> list[tuple[date, Decimal]]:
    """Stored observations of a code, with the last one before ``start``."""
    rows = (
        await session.execute(
            select(IndexValue.date, IndexValue.value)
            .where(
                IndexValue.index_code == code,
                IndexValue.date >= start - timedelta(days=45),
                IndexValue.date <= end,
            )
            .order_by(IndexValue.date)
        )
    ).all()
    return [(d, Decimal(v)) for d, v in rows]


def _weekdays_in_month(year: int, month: int) -> int:
    days = calendar.monthrange(year, month)[1]
    return sum(1 for day in range(1, days + 1) if date(year, month, day).weekday() < 5)


def factor_series(code: str, observations: list[tuple[date, Decimal]], dates: list[date]) -> list[Optional[Decimal]]:
    """Growth factor of an index on each of ``dates`` relative to ``dates[0]``.

    None where the index has no observation yet (the chart leaves a gap).
    """
    if not dates:
        return []
    kind = INDEX_KINDS.get(code, "level")
    if kind == "level":
        obs_dates = [d for d, _ in observations]

        def level(day: date) -> Optional[Decimal]:
            i = bisect_right(obs_dates, day)
            return observations[i - 1][1] if i else None

        base = level(dates[0])
        if base is None or base <= 0:
            # Start at the first observation inside the range instead
            out: list[Optional[Decimal]] = []
            base = None
            for day in dates:
                value = level(day)
                if value is not None and base is None and value > 0:
                    base = value
                out.append(None if value is None or base is None else value / base)
            return out
        return [None if (v := level(d)) is None else v / base for d in dates]

    if kind == "rate_daily":
        rates = dict(observations)
        out = []
        factor = ONE
        cursor = dates[0]
        has_data = bool(observations) and observations[0][0] <= dates[-1]
        for day in dates:
            # Compound every rate dated after the previous point up to this one
            d = cursor + timedelta(days=1)
            while d <= day:
                rate = rates.get(d)
                if rate is not None:
                    factor *= ONE + rate / HUNDRED
                d += timedelta(days=1)
            cursor = day
            out.append(factor if has_data else None)
        return out

    # rate_monthly (IPCA): dated on the 1st; spread over the month's weekdays
    monthly = {(d.year, d.month): r for d, r in observations}
    out = []
    factor = ONE
    cursor = dates[0]
    for day in dates:
        d = cursor + timedelta(days=1)
        while d <= day:
            rate = monthly.get((d.year, d.month))
            if rate is not None and d.weekday() < 5:
                n = _weekdays_in_month(d.year, d.month)
                factor *= Decimal(float(ONE + rate / HUNDRED) ** (1.0 / n))
            d += timedelta(days=1)
        cursor = day
        out.append(factor)
    return out


class UsdBrl:
    """BRL per USD by day: PTAX first, then ``fx_rates``."""

    def __init__(self, points: list[tuple[date, Decimal]]):
        self._dates = [d for d, _ in points]
        self._values = [v for _, v in points]

    def __bool__(self) -> bool:
        return bool(self._dates)

    def on(self, day: date) -> Optional[Decimal]:
        if not self._dates:
            return None
        i = bisect_right(self._dates, day)
        # Before the first known rate, the first one stands in
        return self._values[i - 1] if i else self._values[0]


async def usd_brl(session: AsyncSession, start: date, end: date) -> UsdBrl:
    merged: dict[date, Decimal] = {}
    fx = await session.execute(
        select(FxRate.date, FxRate.rate)
        .where(
            FxRate.base_currency == "USD",
            FxRate.quote_currency == "BRL",
            FxRate.date >= start - timedelta(days=45),
            FxRate.date <= end,
        )
        .order_by(FxRate.date)
    )
    for day, rate in fx.all():
        merged[day] = Decimal(rate)
    for day, rate in await load_series(session, "USDBRL", start, end):
        merged[day] = rate
    if not merged:
        # Nothing in range: the most recent rate there is, before or after
        latest = (
            await session.execute(
                select(FxRate.date, FxRate.rate)
                .where(FxRate.base_currency == "USD", FxRate.quote_currency == "BRL")
                .order_by(FxRate.date.desc())
                .limit(1)
            )
        ).first()
        if latest is not None:
            merged[latest[0]] = Decimal(latest[1])
    return UsdBrl(sorted(merged.items()))

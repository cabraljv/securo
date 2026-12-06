"""Daily history from the market sources the instance already uses (fork).

Two sources, both already on the allowed list (ADR 0016, ADR 0025): Yahoo
Finance for closes, dividends and index points, and the Central Bank of
Brazil's SGS for CDI, Selic, IPCA and the PTAX dollar. Callers are the daily
jobs in ``app.tasks.investment_tasks``; no screen reaches these hosts.

Every function here is plain I/O and returns plain values: storing them is
``market_history_service`` and ``index_service``.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional

import httpx

from app.providers import market_data_guard
from app.providers.benchmark import BCB_SGS_SOAP_URL, BCB_SGS_URL, SGSSoapRateSource
from app.providers.market_price import _normalize_currency_and_price

logger = logging.getLogger(__name__)


class MarketHistoryError(Exception):
    """The source could not answer; the job tries again on its next run."""


@dataclass(frozen=True)
class DailyClose:
    date: date
    close: Decimal


@dataclass(frozen=True)
class DividendEvent:
    ex_date: date
    amount: Decimal  # per share


@dataclass(frozen=True)
class SymbolHistory:
    symbol: str
    currency: str
    closes: list[DailyClose]
    dividends: list[DividendEvent]


def _decimal(value) -> Optional[Decimal]:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite():
        return None
    return number


def _yahoo_history_sync(symbol: str, start: date, end: date) -> SymbolHistory:
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    # Unadjusted closes: the ledger applies its own splits, so the quantity
    # times the close of the day adds up only with the price as quoted then.
    frame = ticker.history(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        interval="1d",
        auto_adjust=False,
        actions=True,
        raise_errors=False,
    )
    try:
        quoted = (ticker.history_metadata or {}).get("currency")
    except Exception:  # noqa: BLE001 - the closes are still usable
        quoted = None
    currency, scale = "USD", Decimal("1")
    if isinstance(quoted, str) and quoted:
        currency, scaled = _normalize_currency_and_price(quoted, 1.0)
        scale = Decimal(str(scaled))
    closes: list[DailyClose] = []
    dividends: list[DividendEvent] = []
    if frame is not None and not frame.empty and "Close" in frame.columns:
        for raw_date, raw_close in frame["Close"].items():
            close = _decimal(raw_close)
            if close is None or close <= 0:
                continue
            day = raw_date.date() if hasattr(raw_date, "date") else raw_date
            closes.append(DailyClose(day, (close * scale).quantize(Decimal("0.000001"))))
        if "Dividends" in frame.columns:
            for raw_date, raw_amount in frame["Dividends"].items():
                amount = _decimal(raw_amount)
                if amount is None or amount <= 0:
                    continue
                day = raw_date.date() if hasattr(raw_date, "date") else raw_date
                dividends.append(DividendEvent(day, (amount * scale).quantize(Decimal("0.00000001"))))
    return SymbolHistory(symbol=symbol, currency=currency.upper(), closes=closes, dividends=dividends)


async def yahoo_history(symbol: str, start: date, end: date) -> SymbolHistory:
    """Daily closes (unadjusted) and dividends of a Yahoo symbol.

    Goes through the instance-wide throttle shared with the quote refresh, so
    a backfill of many symbols never trips Yahoo's rate limit for everyone.
    """
    if await market_data_guard.cooling_down():
        raise MarketHistoryError("Yahoo Finance asked us to back off")
    if not await market_data_guard.take_call_slot():
        raise MarketHistoryError("No Yahoo Finance call slot free right now")
    try:
        return await asyncio.to_thread(_yahoo_history_sync, symbol, start, end)
    except Exception as exc:  # noqa: BLE001 - network or upstream drift
        text = str(exc).lower()
        if "rate" in text and "limit" in text or "429" in text:
            await market_data_guard.start_cooldown()
        raise MarketHistoryError(f"Yahoo Finance history failed for {symbol}: {exc}") from exc


# Fields of Yahoo's quote summary the asset page shows. Numbers stay as Yahoo
# sends them: ratios as fractions (0.12 is 12%), except where noted on the page.
FUNDAMENTAL_FIELDS = (
    "longName", "shortName", "quoteType", "sector", "industry", "category", "fundFamily", "country",
    "marketCap", "enterpriseValue", "totalAssets", "volume", "averageVolume", "sharesOutstanding",
    "trailingPE", "forwardPE", "priceToBook", "priceToSalesTrailing12Months", "enterpriseToEbitda",
    "bookValue", "trailingEps", "forwardEps",
    "returnOnEquity", "returnOnAssets", "profitMargins", "grossMargins", "operatingMargins", "ebitdaMargins",
    "revenueGrowth", "earningsGrowth", "debtToEquity", "currentRatio", "totalRevenue", "netIncomeToCommon",
    "dividendYield", "trailingAnnualDividendYield", "trailingAnnualDividendRate", "dividendRate",
    "payoutRatio", "fiveYearAvgDividendYield",
    "beta", "beta3Year", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "fiftyDayAverage", "twoHundredDayAverage",
    "netExpenseRatio", "annualReportExpenseRatio", "ytdReturn", "threeYearAverageReturn", "fiveYearAverageReturn",
    "circulatingSupply", "maxSupply", "volume24Hr", "currency", "longBusinessSummary",
)
_SUMMARY_CHARS = 700


def _yahoo_fundamentals_sync(symbol: str) -> dict:
    import yfinance as yf

    info = yf.Ticker(symbol).info or {}
    out: dict = {}
    for key in FUNDAMENTAL_FIELDS:
        value = info.get(key)
        if value is None or isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            number = float(value)
            if number != number or number in (float("inf"), float("-inf")):
                continue
            out[key] = number
        elif isinstance(value, str) and value.strip():
            text = value.strip()
            out[key] = text[:_SUMMARY_CHARS] if key == "longBusinessSummary" else text[:120]
    return out


async def yahoo_fundamentals(symbol: str) -> dict:
    """Valuation, profitability and size figures of a Yahoo symbol (empty when unknown)."""
    if await market_data_guard.cooling_down():
        raise MarketHistoryError("Yahoo Finance asked us to back off")
    if not await market_data_guard.take_call_slot():
        raise MarketHistoryError("No Yahoo Finance call slot free right now")
    try:
        return await asyncio.to_thread(_yahoo_fundamentals_sync, symbol)
    except Exception as exc:  # noqa: BLE001 - network or upstream drift
        text = str(exc).lower()
        if "rate" in text and "limit" in text or "429" in text:
            await market_data_guard.start_cooldown()
        raise MarketHistoryError(f"Yahoo Finance fundamentals failed for {symbol}: {exc}") from exc


# SGS series numbers
SGS_SERIES = {"CDI": 12, "SELIC": 11, "IPCA": 433, "USDBRL": 1}

# The JSON API refuses daily ranges longer than ten years
_SGS_CHUNK_DAYS = 365 * 5


def _parse_sgs_rows(rows: object, date_field: str, value_field: str) -> list[tuple[date, Decimal]]:
    out: list[tuple[date, Decimal]] = []
    if not isinstance(rows, list):
        raise MarketHistoryError("Unexpected SGS answer")
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            day = datetime.strptime(str(row.get(date_field, "")), "%d/%m/%Y").date()
        except ValueError:
            continue
        value = _decimal(str(row.get(value_field, "")).replace(",", "."))
        if value is None:
            continue
        out.append((day, value))
    return out


async def sgs_series(code: str, start: date, end: date, *, client: Optional[httpx.AsyncClient] = None) -> list[tuple[date, Decimal]]:
    """Observations of an SGS series between two dates (inclusive).

    The JSON API first, the SOAP service the benchmark provider already uses
    as the fallback. Monthly series (IPCA) come dated on the 1st of the month.
    """
    series = SGS_SERIES[code]
    owns = client is None
    http = client or httpx.AsyncClient(timeout=30, follow_redirects=True)
    try:
        out: dict[date, Decimal] = {}
        chunk_start = start
        while chunk_start <= end:
            chunk_end = min(end, chunk_start + timedelta(days=_SGS_CHUNK_DAYS))
            rows: list[tuple[date, Decimal]]
            try:
                response = await http.get(
                    BCB_SGS_URL.format(series=series),
                    params={
                        "formato": "json",
                        "dataInicial": chunk_start.strftime("%d/%m/%Y"),
                        "dataFinal": chunk_end.strftime("%d/%m/%Y"),
                    },
                )
                if response.status_code == 404:
                    rows = []  # no observation in the range
                else:
                    response.raise_for_status()
                    rows = _parse_sgs_rows(response.json(), "data", "valor")
            except (httpx.HTTPError, ValueError, MarketHistoryError) as exc:
                logger.info("SGS JSON failed for %s (%s); trying SOAP", code, exc)
                source = SGSSoapRateSource(
                    name="BCB SGS SOAP", url=BCB_SGS_SOAP_URL, series=series,
                    date_field="DATA", rate_field="VALOR", date_format="%d/%m/%Y",
                )
                try:
                    soap_rows = await source.rows(http, chunk_start, chunk_end)
                except Exception as soap_exc:  # noqa: BLE001
                    raise MarketHistoryError(f"SGS series {series} failed: {soap_exc}") from soap_exc
                rows = _parse_sgs_rows(soap_rows, "DATA", "VALOR")
            for day, value in rows:
                if start <= day <= end:
                    out[day] = value
            chunk_start = chunk_end + timedelta(days=1)
        return sorted(out.items())
    finally:
        if owns:
            await http.aclose()

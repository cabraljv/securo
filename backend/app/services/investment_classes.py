"""Which holdings are investments, their asset class and their market symbol (fork).

Shared by the snapshot engine, the screen reads and the market-history jobs,
so the three always agree on what a holding is.
"""

from __future__ import annotations

import re
from typing import Optional

from app.models.asset import Asset

# Asset types that are possessions, not investments
NON_INVESTMENT_TYPES = frozenset({"real_estate", "vehicle", "valuable", "other"})

# Order the screen lists the classes in
ASSET_CLASSES = (
    "stocks_br",  # ações
    "fiis",
    "etfs",
    "bdrs",
    "stocks_us",  # stocks / REITs / ETFs abroad
    "treasury",  # Tesouro Direto
    "fixed_income",  # CDB, LCI, LCA, debêntures
    "funds",
    "crypto",
    "other",
)

_B3_TICKER = re.compile(r"^[A-Z]{4}\d{1,2}[A-Z]?$")
# Yahoo's crypto pairs: BTC-USD, ETH-BRL, SOL-USD
_CRYPTO_PAIR = re.compile(r"^[A-Z0-9]{2,10}-(USD|USDT|BRL|EUR)$")

# Pluggy's investment subtypes (external_metadata["subtype"])
_SUBTYPE_CLASS = {
    "STOCK": "stocks_br",
    "REAL_ESTATE_FUND": "fiis",
    "ETF": "etfs",
    "BDR": "bdrs",
    "TREASURY": "treasury",
    "CDB": "fixed_income",
    "LCI": "fixed_income",
    "LCA": "fixed_income",
    "LC": "fixed_income",
    "LIG": "fixed_income",
    "LF": "fixed_income",
    "CRI": "fixed_income",
    "CRA": "fixed_income",
    "DEBENTURES": "fixed_income",
    "DEBENTURE": "fixed_income",
    "CORPORATE_DEBT": "fixed_income",
    "INVESTMENT_FUND": "funds",
    "MULTIMARKET_FUND": "funds",
    "FIXED_INCOME_FUND": "funds",
    "STOCK_FUND": "funds",
    "EXCHANGE_FUND": "funds",
    "OFFSHORE_FUND": "funds",
    "FIP_FUND": "funds",
    "PENSION": "funds",
    "COE": "fixed_income",
    "CRYPTO": "crypto",
}
_TYPE_CLASS = {
    "EQUITY": "stocks_br",
    "ETF": "etfs",
    "FIXED_INCOME": "fixed_income",
    "MUTUAL_FUND": "funds",
    "SECURITY": "funds",
    "COE": "fixed_income",
}


def is_investment(asset: Asset) -> bool:
    return bool(asset.ticker) or asset.type not in NON_INVESTMENT_TYPES


def _metadata(asset: Asset) -> dict:
    return asset.external_metadata if isinstance(asset.external_metadata, dict) else {}


def _b3_code(asset: Asset) -> Optional[str]:
    """A B3 ticker for the holding, from its ticker, its provider code or its name."""
    ticker = (asset.ticker or "").upper()
    if ticker.endswith(".SA"):
        return ticker[:-3]
    if asset.ticker:
        return None
    meta = _metadata(asset)
    for raw in (meta.get("code"), asset.name):
        code = str(raw or "").strip().upper()
        if _B3_TICKER.match(code):
            return code
    return None


def asset_class(asset: Asset) -> str:
    ticker = (asset.ticker or "").upper()
    if ticker.startswith("TD:"):
        return "treasury"
    if asset.type == "crypto":
        return "crypto"
    meta = _metadata(asset)
    subtype = str(meta.get("subtype") or "").upper().replace("-", "_").replace(" ", "_")
    if subtype in _SUBTYPE_CLASS:
        return _SUBTYPE_CLASS[subtype]
    if "tesouro" in (asset.name or "").lower():
        return "treasury"
    code = _b3_code(asset)
    if code is not None:
        if asset.type == "etf":
            return "etfs"
        if code[-2:] in ("32", "33", "34", "35", "39"):
            return "bdrs"
        if code.endswith("11") and asset.type in ("fund", "investment", "fii"):
            return "fiis"
        return "stocks_br"
    if ticker:
        if _CRYPTO_PAIR.match(ticker):
            return "crypto"
        if asset.type == "etf":
            return "etfs" if asset.currency == "BRL" else "stocks_us"
        if asset.type == "fund":
            return "funds"
        if asset.type == "stock":
            return "stocks_br" if asset.currency == "BRL" else "stocks_us"
        # A ticker priced abroad (AAPL, VOO, O) entered as a plain investment
        if asset.currency != "BRL":
            return "stocks_us"
    raw_type = str(meta.get("type") or "").upper().replace("-", "_").replace(" ", "_")
    if raw_type in _TYPE_CLASS:
        return _TYPE_CLASS[raw_type]
    if asset.type in ("bond", "fixed_income"):
        return "fixed_income"
    if asset.type == "fund":
        return "funds"
    return "other"


# A synced Tesouro Direto bond is named after its title and maturity year
# ("Tesouro IPCA+ 2029", "Tesouro Selic 2028"); the year is dropped to get the
# title the official CSV uses.
_TESOURO_NAME = re.compile(r"^\s*(tesouro\s.+?)\s+(\d{4})\s*$", re.IGNORECASE)


def _tesouro_symbol(asset: Asset) -> Optional[str]:
    """The ``TD:`` symbol of a synced Tesouro Direto holding, from its name and maturity."""
    from app.providers.tesouro_direto import tesouro_symbol_for

    match = _TESOURO_NAME.match(asset.name or "")
    if match is None or asset.maturity_date is None:
        return None
    if int(match.group(2)) != asset.maturity_date.year:
        return None
    return tesouro_symbol_for(match.group(1), asset.maturity_date).upper()


def market_symbol(asset: Asset) -> Optional[str]:
    """The symbol whose daily closes value this holding, if it has one.

    A market-priced holding's own ticker (Yahoo, or ``TD:`` for Tesouro
    Direto). A synced B3 holding (Pluggy reports ``PETR4`` with no ticker)
    gets the Yahoo symbol ``PETR4.SA``, so its value moves every day with the
    market instead of only when the bank syncs.
    """
    if asset.ticker:
        return asset.ticker.upper()
    if asset.currency != "BRL":
        return None
    if asset_class(asset) == "treasury":
        return _tesouro_symbol(asset)
    if asset_class(asset) not in ("stocks_br", "fiis", "etfs", "bdrs"):
        return None
    code = _b3_code(asset)
    return f"{code}.SA" if code else None

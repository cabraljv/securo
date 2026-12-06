"""Investments tab (fork): snapshots, quota returns, indices, proventos, holdings."""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.app_clock import app_today
from app.models.asset import Asset
from app.models.asset_income import AssetIncome
from app.models.asset_transaction import AssetTransaction
from app.models.asset_value import AssetValue
from app.models.fx_rate import FxRate
from app.models.market_data import IndexValue, MarketDividend, MarketPrice
from app.models.portfolio_snapshot import PortfolioSnapshot
from app.services import income_service, index_service, portfolio_snapshot_service
from app.services.investment_classes import asset_class, market_symbol


def _market_asset(user, workspace, ticker="PETR4.SA", currency="BRL", **kw) -> Asset:
    return Asset(
        id=uuid.uuid4(),
        user_id=user.id,
        workspace_id=workspace.id,
        name=kw.pop("name", ticker),
        type=kw.pop("type", "stock"),
        currency=currency,
        valuation_method="market_price",
        ticker=ticker,
        source="yfinance",
        **kw,
    )


def _trade(asset, kind, day, qty, price, fee="0") -> AssetTransaction:
    return AssetTransaction(
        asset_id=asset.id,
        workspace_id=asset.workspace_id,
        kind=kind,
        quantity=Decimal(qty),
        price=Decimal(price),
        fee=Decimal(fee),
        date=day,
        source="manual",
        created_at=datetime.now(timezone.utc),
    )


def _closes(symbol, start, prices, currency="BRL"):
    return [
        MarketPrice(symbol=symbol, date=start + timedelta(days=i), close=Decimal(p), currency=currency, source="yahoo")
        for i, p in enumerate(prices)
    ]


async def _snapshots(session, workspace_id, currency="BRL", scope="total"):
    rows = await session.execute(
        select(PortfolioSnapshot)
        .where(
            PortfolioSnapshot.workspace_id == workspace_id,
            PortfolioSnapshot.currency == currency,
            PortfolioSnapshot.scope == scope,
        )
        .order_by(PortfolioSnapshot.date)
    )
    return list(rows.scalars())


@pytest.mark.asyncio
async def test_quota_ignores_contributions_and_tracks_market(session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=4)
    asset = _market_asset(test_user, test_workspace)
    session.add(asset)
    await session.flush()
    # Buy 10 @ 10 on d0; price 10, 11, 11, 12.1, 12.1. Buy 10 more @ 11 on d0+1.
    session.add_all(
        [_trade(asset, "buy", d0, "10", "10"), _trade(asset, "buy", d0 + timedelta(days=1), "10", "11")]
        + _closes("PETR4.SA", d0, ["10", "11", "11", "12.1", "12.1"])
    )
    session.add(FxRate(base_currency="USD", quote_currency="BRL", date=d0, rate=Decimal("5"), source="test"))
    await session.commit()

    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert [r.date for r in rows] == [d0 + timedelta(days=i) for i in range(5)]
    last = rows[-1]
    assert last.market_value == Decimal("242.00")  # 20 × 12.1
    assert last.invested == Decimal("210.00")  # 100 + 110
    # Market went 10 → 12.1: +21%, whatever was added on the way
    assert rows[-1].quota == Decimal("1.2100000000")
    assert rows[1].net_flow == Decimal("110.00")

    usd = await _snapshots(session, test_workspace.id, "USD")
    assert usd[-1].market_value == Decimal("48.40")  # at 5 BRL per USD
    # Flat exchange rate: same return in dollars
    assert usd[-1].quota == rows[-1].quota


@pytest.mark.asyncio
async def test_sell_and_provento_count_as_return(session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=2)
    asset = _market_asset(test_user, test_workspace)
    session.add(asset)
    await session.flush()
    session.add_all(
        [_trade(asset, "buy", d0, "10", "10"), _trade(asset, "sell", d0 + timedelta(days=1), "5", "10")]
        + _closes("PETR4.SA", d0, ["10", "10", "10"])
    )
    session.add(
        AssetIncome(
            workspace_id=test_workspace.id, asset_id=asset.id, kind="dividend",
            gross_amount=Decimal("5"), tax_withheld=Decimal("0"), amount=Decimal("5"),
            currency="BRL", pay_date=d0 + timedelta(days=2), source="manual",
        )
    )
    await session.commit()

    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    # Sold at the market price: no gain; invested halves
    assert rows[1].quota == Decimal("1.0000000000")
    assert rows[1].invested == Decimal("50.00")
    # R$ 5 of dividends on R$ 50 held: +10%
    assert rows[2].income == Decimal("5.00")
    assert rows[2].quota == Decimal("1.1000000000")


@pytest.mark.asyncio
async def test_synced_holding_uses_valuations_and_share_counts(session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=2)
    asset = Asset(
        id=uuid.uuid4(), user_id=test_user.id, workspace_id=test_workspace.id, name="ITUB4",
        type="investment", currency="BRL", valuation_method="manual", source="pluggy",
        external_metadata={"type": "EQUITY", "subtype": "STOCK", "code": "ITUB4"},
    )
    session.add(asset)
    await session.flush()
    # 100 shares @ 30, then 100 @ 33, then 150 @ 33 (50 bought)
    session.add_all(
        [
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("3000"), price=Decimal("30"), date=d0, source="sync"),
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("3300"), price=Decimal("33"), date=d0 + timedelta(days=1), source="sync"),
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("4950"), price=Decimal("33"), date=d0 + timedelta(days=2), source="sync"),
        ]
    )
    await session.commit()
    assert market_symbol(asset) == "ITUB4.SA"
    assert asset_class(asset) == "stocks_br"

    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert rows[0].net_flow == Decimal("3000.00")
    assert rows[1].quota == Decimal("1.1000000000")
    assert rows[2].net_flow == Decimal("1650.00")  # 50 × 33
    assert rows[2].quota == Decimal("1.1000000000")
    assert rows[2].invested == Decimal("4650.00")


@pytest.mark.asyncio
async def test_fixed_income_drop_is_a_redemption(session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=1)
    asset = Asset(
        id=uuid.uuid4(), user_id=test_user.id, workspace_id=test_workspace.id, name="CDB BRB",
        type="investment", currency="BRL", valuation_method="manual", source="pluggy",
        purchase_price=Decimal("1000"),
        external_metadata={"type": "FIXED_INCOME", "subtype": "CDB"},
    )
    session.add(asset)
    await session.flush()
    session.add_all(
        [
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("1100"), date=d0, source="sync"),
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("550"), date=d0 + timedelta(days=1), source="sync"),
        ]
    )
    await session.commit()
    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert rows[0].invested == Decimal("1000.00")  # the bank's purchase price
    assert rows[1].net_flow == Decimal("-550.00")
    assert rows[1].quota == Decimal("1.0000000000")
    assert rows[1].invested == Decimal("500.00")



async def test_sold_holding_leaves_the_portfolio(session, test_user, test_workspace):
    """A provider TOTAL_WITHDRAWAL (sell_date) is a redemption; closed on its first
    valuation, it never counts at all."""
    today = app_today()
    d0 = today - timedelta(days=3)

    def cdb(name, sell_date):
        return Asset(
            id=uuid.uuid4(), user_id=test_user.id, workspace_id=test_workspace.id, name=name,
            type="investment", currency="BRL", valuation_method="manual", source="pluggy",
            sell_date=sell_date, external_metadata={"type": "FIXED_INCOME", "subtype": "CDB"},
        )

    kept, redeemed, stale = cdb("CDB A", None), cdb("CDB B", d0 + timedelta(days=2)), cdb("CDB C", d0)
    session.add_all([kept, redeemed, stale])
    await session.flush()
    for asset in (kept, redeemed, stale):
        session.add(AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("1000"), date=d0, source="sync"))
    await session.commit()
    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert rows[0].market_value == Decimal("2000.00")  # the stale one never counts
    assert rows[2].market_value == Decimal("1000.00")
    assert rows[2].net_flow == Decimal("-1000.00")  # a redemption, not a loss
    assert rows[2].quota == rows[0].quota
    assert rows[-1].market_value == Decimal("1000.00")

def test_index_factor_series():
    d = date(2026, 1, 5)  # a Monday
    dates = [d + timedelta(days=i) for i in range(3)]
    cdi = [(d + timedelta(days=1), Decimal("0.05")), (d + timedelta(days=2), Decimal("0.05"))]
    factors = index_service.factor_series("CDI", cdi, dates)
    assert factors[0] == 1
    assert factors[2] == Decimal("1.0005") * Decimal("1.0005")

    level = [(d, Decimal("100")), (d + timedelta(days=2), Decimal("110"))]
    assert index_service.factor_series("IBOV", level, dates) == [1, 1, Decimal("1.1")]

    ipca = [(date(2026, 1, 1), Decimal("1"))]
    month = [date(2025, 12, 31), date(2026, 1, 31)]
    total = index_service.factor_series("IPCA", ipca, month)[-1]
    assert abs(float(total) - 1.01) < 1e-9


@pytest.mark.asyncio
async def test_api_summary_returns_and_monthly(client, auth_headers, session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=3)
    asset = _market_asset(test_user, test_workspace)
    session.add(asset)
    await session.flush()
    session.add_all([_trade(asset, "buy", d0, "10", "10")] + _closes("PETR4.SA", d0, ["10", "10", "10", "11"]))
    session.add_all(
        [IndexValue(index_code="CDI", date=d0 + timedelta(days=i), value=Decimal("0.05"), kind="rate_daily") for i in range(4)]
    )
    await session.commit()

    r = await client.get("/api/investments/summary", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert Decimal(body["market_value"]) == Decimal("110")
    assert Decimal(body["invested"]) == Decimal("100")
    assert body["available_currencies"] == ["BRL"]  # no exchange rate stored
    assert body["missing_history"] == []

    r = await client.get("/api/investments/returns?indices=CDI,IBOV", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available_indices"] == ["CDI"]
    assert abs(body["totals"]["portfolio"] - 0.10) < 1e-9
    assert body["totals"]["CDI"] > 0

    r = await client.get("/api/investments/monthly-returns", headers=auth_headers)
    assert r.status_code == 200
    years = r.json()["years"]
    assert years and len(years[0]["months"]) == 12

    r = await client.get("/api/investments/evolution?granularity=day", headers=auth_headers)
    assert r.status_code == 200
    assert len(r.json()["points"]) == 4


@pytest.mark.asyncio
async def test_api_holdings_by_class(client, auth_headers, session, test_user, test_workspace):
    session.add(
        Asset(
            id=uuid.uuid4(), user_id=test_user.id, workspace_id=test_workspace.id, name="CDB X",
            type="investment", currency="BRL", valuation_method="manual", source="pluggy",
            purchase_price=Decimal("1000"), external_metadata={"type": "FIXED_INCOME", "subtype": "CDB"},
        )
    )
    house = Asset(
        id=uuid.uuid4(), user_id=test_user.id, workspace_id=test_workspace.id, name="Casa",
        type="real_estate", currency="BRL", valuation_method="manual",
    )
    session.add(house)
    await session.flush()
    cdb = (await session.execute(select(Asset).where(Asset.name == "CDB X"))).scalar_one()
    session.add(AssetValue(asset_id=cdb.id, workspace_id=test_workspace.id, amount=Decimal("1100"), date=app_today(), source="sync"))
    session.add(AssetValue(asset_id=house.id, workspace_id=test_workspace.id, amount=Decimal("500000"), date=app_today(), source="manual"))
    await session.commit()

    r = await client.get("/api/investments/holdings", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [c["asset_class"] for c in body["classes"]] == ["fixed_income"]  # the house is not an investment
    row = body["classes"][0]["holdings"][0]
    assert Decimal(row["value"]) == Decimal("1100")
    assert Decimal(row["gain"]) == Decimal("100")
    assert row["weight"] == 1.0

    r = await client.get("/api/investments/allocation", headers=auth_headers)
    assert r.json()["by_class"][0]["key"] == "fixed_income"


@pytest.mark.asyncio
async def test_income_crud_and_viewer_cannot_write(client, auth_headers, viewer_auth_headers, session, test_user, test_workspace):
    asset = _market_asset(test_user, test_workspace)
    session.add(asset)
    await session.commit()
    payload = {
        "asset_id": str(asset.id), "kind": "jcp", "pay_date": str(app_today()),
        "quantity": "100", "amount_per_unit": "0.5", "tax_withheld": "7.5",
    }
    r = await client.post("/api/investments/incomes", json=payload, headers=viewer_auth_headers)
    assert r.status_code == 403
    r = await client.post("/api/investments/incomes", json=payload, headers=auth_headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert Decimal(body["gross_amount"]) == Decimal("50")
    assert Decimal(body["amount"]) == Decimal("42.5")
    income_id = body["id"]

    r = await client.patch(f"/api/investments/incomes/{income_id}", json={"tax_withheld": "0"}, headers=auth_headers)
    assert r.status_code == 200
    assert Decimal(r.json()["amount"]) == Decimal("50")

    r = await client.post("/api/investments/incomes", json={**payload, "kind": "bonus"}, headers=auth_headers)
    assert r.status_code == 422

    r = await client.get("/api/investments/income", headers=auth_headers)
    assert r.status_code == 200
    assert Decimal(r.json()["total_12m"]) == Decimal("50")

    r = await client.delete(f"/api/investments/incomes/{income_id}", headers=auth_headers)
    assert r.status_code == 204
    r = await client.get("/api/investments/incomes", headers=auth_headers)
    assert r.json() == []


@pytest.mark.asyncio
async def test_detect_dividends_once_and_respects_dismissal(session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=20)
    asset = _market_asset(test_user, test_workspace, ticker="BBAS3.SA")
    session.add(asset)
    await session.flush()
    session.add_all(
        [
            _trade(asset, "buy", d0, "100", "20"),
            _trade(asset, "sell", d0 + timedelta(days=5), "40", "20"),
            # Before the first buy: not earned
            MarketDividend(symbol="BBAS3.SA", ex_date=d0 - timedelta(days=3), amount=Decimal("1"), currency="BRL", source="yahoo"),
            # 60 shares held the day before
            MarketDividend(symbol="BBAS3.SA", ex_date=d0 + timedelta(days=10), amount=Decimal("0.25"), currency="BRL", source="yahoo"),
        ]
    )
    await session.commit()

    assert await income_service.detect_dividends(session, test_workspace.id) == 1
    assert await income_service.detect_dividends(session, test_workspace.id) == 0
    row = (await session.execute(select(AssetIncome))).scalar_one()
    assert row.source == "market"
    assert row.quantity == Decimal("60")
    assert row.amount == Decimal("15.00")

    await income_service.delete_income(session, row.id, test_workspace.id)
    assert await income_service.detect_dividends(session, test_workspace.id) == 0
    listed = await income_service.list_incomes(session, test_workspace.id)
    assert listed == []


@pytest.mark.asyncio
async def test_rebuild_route_and_viewer_reads(client, auth_headers, viewer_auth_headers):
    r = await client.post("/api/investments/rebuild", headers=viewer_auth_headers)
    assert r.status_code == 403
    r = await client.post("/api/investments/rebuild", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == {"rows": 0, "dividends_detected": 0}
    r = await client.get("/api/investments/summary?currency=USD", headers=viewer_auth_headers)
    assert r.status_code == 200
    assert r.json()["as_of"] is None


def test_classes_from_tickers():
    def a(**kw):
        base = dict(name="x", type="stock", currency="BRL", ticker=None, external_metadata=None)
        base.update(kw)
        return Asset(**base)

    assert asset_class(a(ticker="HGLG11.SA", type="fund")) == "fiis"
    assert asset_class(a(ticker="AAPL34.SA")) == "bdrs"
    assert asset_class(a(ticker="BOVA11.SA", type="etf")) == "etfs"
    assert asset_class(a(ticker="AAPL", currency="USD")) == "stocks_us"
    assert asset_class(a(ticker="BTC-USD", type="crypto", currency="USD")) == "crypto"
    assert asset_class(a(ticker="ETH-USD", type="investment", currency="USD")) == "crypto"
    assert asset_class(a(ticker="SOL-BRL", type="investment")) == "crypto"
    assert asset_class(a(ticker="VOO", type="investment", currency="USD")) == "stocks_us"
    assert market_symbol(a(ticker="btc-usd", type="investment", currency="USD")) == "BTC-USD"
    assert asset_class(a(ticker="TD:ABCDEF12:2029-05-15", type="bond")) == "treasury"
    assert asset_class(a(name="Tesouro Selic 2028", type="investment", external_metadata={"subtype": "TREASURY"})) == "treasury"
    assert market_symbol(a(name="VALE3", type="investment", external_metadata={"code": "VALE3", "subtype": "STOCK"})) == "VALE3.SA"
    assert market_symbol(a(name="CDB", type="investment", external_metadata={"subtype": "CDB"})) is None


def _synced_stock(user, workspace, connection, code="ITUB4", units="150", **kw) -> Asset:
    return Asset(
        id=uuid.uuid4(), user_id=user.id, workspace_id=workspace.id, name=code,
        type="investment", currency="BRL", valuation_method="manual", source="pluggy",
        connection_id=connection.id, units=Decimal(units),
        external_metadata={"type": "EQUITY", "subtype": "STOCK", "code": code}, **kw,
    )


@pytest.mark.asyncio
async def test_synced_holding_with_matching_ledger_uses_its_trades(session, test_user, test_workspace, test_connection):
    today = app_today()
    d0 = today - timedelta(days=3)
    asset = _synced_stock(test_user, test_workspace, test_connection)
    session.add(asset)
    await session.flush()
    session.add_all(
        [
            # Imported history: 100 @ 30, then 50 @ 33; the provider reports 150
            _trade(asset, "buy", d0, "100", "30"),
            _trade(asset, "buy", d0 + timedelta(days=2), "50", "33"),
            # The provider's only valuation, from the first sync
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("4950"), price=Decimal("33"), date=today, source="sync"),
            *_closes("ITUB4.SA", d0, ["30", "33", "33", "33"]),
        ]
    )
    await session.commit()

    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert rows[0].date == d0  # from the first trade, not the first sync
    assert rows[0].net_flow == Decimal("3000.00")
    assert rows[1].quota == Decimal("1.1000000000")
    assert rows[2].net_flow == Decimal("1650.00")
    assert rows[-1].market_value == Decimal("4950.00")
    assert rows[-1].invested == Decimal("4650.00")


@pytest.mark.asyncio
async def test_synced_holding_keeps_valuations_when_ledger_does_not_add_up(session, test_user, test_workspace, test_connection):
    today = app_today()
    d0 = today - timedelta(days=3)
    asset = _synced_stock(test_user, test_workspace, test_connection, units="151")
    session.add(asset)
    await session.flush()
    session.add_all(
        [
            _trade(asset, "buy", d0, "100", "30"),
            _trade(asset, "buy", d0 + timedelta(days=2), "50", "33"),
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("4983"), price=Decimal("33"), date=today, source="sync"),
        ]
    )
    await session.commit()

    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert rows[0].date == today
    assert rows[0].market_value == Decimal("4983.00")


@pytest.mark.asyncio
async def test_closed_synced_holding_with_ledger_sold_to_zero(session, test_user, test_workspace, test_connection):
    today = app_today()
    d0 = today - timedelta(days=3)
    asset = _synced_stock(test_user, test_workspace, test_connection, units="100", sell_date=today)
    session.add(asset)
    await session.flush()
    session.add_all([_trade(asset, "buy", d0, "100", "30"), _trade(asset, "sell", d0 + timedelta(days=1), "100", "31")])
    await session.commit()

    assert portfolio_snapshot_service.uses_ledger(asset, [_trade(asset, "buy", d0, "100", "30"), _trade(asset, "sell", d0, "100", "31")])
    await portfolio_snapshot_service.rebuild(session, test_workspace.id)
    rows = await _snapshots(session, test_workspace.id)
    assert rows[0].date == d0
    assert rows[1].net_flow == Decimal("-3100.00")
    assert rows[-1].market_value == Decimal("0.00")


def test_synced_tesouro_gets_its_td_symbol():
    from app.providers.tesouro_direto import tesouro_symbol_for

    def bond(name, maturity):
        return Asset(
            name=name, type="investment", currency="BRL", ticker=None, maturity_date=maturity,
            external_metadata={"subtype": "TREASURY"},
        )

    assert market_symbol(bond("Tesouro IPCA+ 2029", date(2029, 5, 15))) == tesouro_symbol_for("Tesouro IPCA+", date(2029, 5, 15)).upper()
    assert market_symbol(bond("Tesouro Selic 2028", date(2028, 3, 1))) == tesouro_symbol_for("Tesouro Selic", date(2028, 3, 1)).upper()
    # Name and maturity disagree, or no year: no guess
    assert market_symbol(bond("Tesouro IPCA+ 2035", date(2029, 5, 15))) is None
    assert market_symbol(bond("NTN-B Princ - Tesouro IPCA 2029", date(2029, 5, 15))) is None
    assert market_symbol(bond("Tesouro Selic 2028", None)) is None


@pytest.mark.asyncio
async def test_detect_dividends_skips_an_imported_provento_dated_on_the_data_com(session, test_user, test_workspace):
    today = app_today()
    d0 = today - timedelta(days=20)
    asset = _market_asset(test_user, test_workspace, ticker="ITSA4.SA")
    session.add(asset)
    await session.flush()
    data_com = d0 + timedelta(days=9)
    session.add_all(
        [
            _trade(asset, "buy", d0, "100", "10"),
            # Imported from another tracker, dated on the data com
            AssetIncome(
                workspace_id=test_workspace.id, asset_id=asset.id, kind="jcp", quantity=Decimal("100"),
                amount_per_unit=Decimal("0.2"), gross_amount=Decimal("20"), tax_withheld=Decimal("3"),
                amount=Decimal("17"), currency="BRL", ex_date=data_com, pay_date=today, source="manual",
            ),
            # Yahoo's ex date for the same payment is the next business day
            MarketDividend(symbol="ITSA4.SA", ex_date=data_com + timedelta(days=3), amount=Decimal("0.2"), currency="BRL", source="yahoo"),
            # A different payment, weeks away, is still detected
            MarketDividend(symbol="ITSA4.SA", ex_date=d0 + timedelta(days=1), amount=Decimal("0.1"), currency="BRL", source="yahoo"),
        ]
    )
    await session.commit()

    assert await income_service.detect_dividends(session, test_workspace.id) == 1
    rows = (await session.execute(select(AssetIncome).where(AssetIncome.source == "market"))).scalars().all()
    assert [r.ex_date for r in rows] == [d0 + timedelta(days=1)]


@pytest.mark.asyncio
async def test_detect_dividends_counts_a_synced_holdings_imported_ledger(session, test_user, test_workspace, test_connection):
    today = app_today()
    d0 = today - timedelta(days=20)
    asset = _synced_stock(test_user, test_workspace, test_connection, code="BBAS3", units="60")
    session.add(asset)
    await session.flush()
    session.add_all(
        [
            _trade(asset, "buy", d0, "100", "20"),
            _trade(asset, "sell", d0 + timedelta(days=5), "40", "20"),
            MarketDividend(symbol="BBAS3.SA", ex_date=d0 + timedelta(days=3), amount=Decimal("0.5"), currency="BRL", source="yahoo"),
        ]
    )
    await session.commit()

    # No sync valuation yet, but the ledger knows 100 shares were held
    assert await income_service.detect_dividends(session, test_workspace.id) == 1
    row = (await session.execute(select(AssetIncome))).scalar_one()
    assert row.quantity == Decimal("100")


@pytest.mark.asyncio
async def test_api_asset_page(client, auth_headers, session, test_user, test_workspace):
    from app.models.market_data import MarketFundamentals

    today = app_today()
    start = today - timedelta(days=399)
    asset = _market_asset(test_user, test_workspace, ticker="PETR4.SA")
    session.add(asset)
    await session.flush()
    d_buy = today - timedelta(days=200)
    # 400 days of closes rising 10 → 13.99, one dividend in the last year and one before it
    closes = [str(Decimal("10") + Decimal(i) / 100) for i in range(400)]
    session.add_all(
        [
            _trade(asset, "buy", d_buy, "10", "12"),
            _trade(asset, "sell", d_buy + timedelta(days=10), "4", "12.5"),
            *_closes("PETR4.SA", start, closes),
            MarketDividend(symbol="PETR4.SA", ex_date=today - timedelta(days=30), amount=Decimal("0.70"), currency="BRL", source="yahoo"),
            MarketDividend(symbol="PETR4.SA", ex_date=today - timedelta(days=380), amount=Decimal("0.50"), currency="BRL", source="yahoo"),
            AssetIncome(
                workspace_id=test_workspace.id, asset_id=asset.id, kind="dividend", quantity=Decimal("6"),
                amount_per_unit=Decimal("0.7"), gross_amount=Decimal("4.20"), tax_withheld=Decimal("0"),
                amount=Decimal("4.20"), currency="BRL", ex_date=today - timedelta(days=30), pay_date=today - timedelta(days=20),
            ),
            MarketFundamentals(symbol="PETR4.SA", as_of=today, data={"trailingPE": 4.5, "priceToBook": 1.1, "sector": "Energy"}),
        ]
    )
    await session.commit()

    r = await client.get(f"/api/investments/assets/{asset.id}", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ticker"] == "PETR4.SA" and body["symbol"] == "PETR4.SA"
    assert body["asset_class"] == "stocks_br"
    assert body["can_trade"] is True
    assert len(body["prices"]) == 400
    assert [t["kind"] for t in body["trades"]] == ["buy", "sell"]
    # Position: 6 units at the last close, cost 6 x 12 by average cost
    last = body["position"][-1]
    assert Decimal(last["value"]) == Decimal("83.94")
    assert Decimal(last["invested"]) == Decimal("72.00")
    assert body["position"][0]["date"] == d_buy.isoformat()
    assert Decimal(body["total_bought"]) == Decimal("120.00")
    assert body["first_trade_date"] == d_buy.isoformat()
    # Returns from the stored closes
    assert abs(body["price_returns"]["12m"] - (13.99 / (10 + 34 / 100) - 1)) < 1e-6
    assert body["price_returns"]["since_first_trade"] > 0
    assert body["risk"]["max_drawdown_12m"] == 0
    assert Decimal(body["risk"]["high_52w"]) == Decimal("13.99")
    # Dividend yield over the last 12 months only; per year with its yield
    assert abs(body["dy_12m"] - 0.70 / 13.99) < 1e-9
    assert [y["year"] for y in body["dividend_years"]] == sorted({(today - timedelta(days=380)).year, (today - timedelta(days=30)).year})
    assert Decimal(body["income_received"]) == Decimal("4.20")
    assert len(body["incomes"]) == 1
    assert body["fundamentals"]["trailingPE"] == 4.5
    assert body["fundamentals_as_of"] == today.isoformat()

    r = await client.get(f"/api/investments/assets/{uuid.uuid4()}", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_asset_page_of_a_valued_holding(client, auth_headers, session, test_user, test_workspace):
    today = app_today()
    asset = Asset(
        id=uuid.uuid4(), user_id=test_user.id, workspace_id=test_workspace.id, name="CDB BRB",
        type="investment", currency="BRL", valuation_method="manual", source="pluggy",
        external_metadata={"subtype": "CDB", "issuer": "BRB", "rate": "115", "rateType": "CDI"},
        maturity_date=today + timedelta(days=400),
    )
    session.add(asset)
    await session.flush()
    session.add_all(
        [
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("1000"), date=today - timedelta(days=2), source="sync"),
            AssetValue(asset_id=asset.id, workspace_id=test_workspace.id, amount=Decimal("1001"), date=today, source="sync"),
        ]
    )
    await session.commit()

    r = await client.get(f"/api/investments/assets/{asset.id}", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["asset_class"] == "fixed_income"
    assert body["symbol"] is None and body["prices"] == []
    assert body["rate"] == "115% CDI" and body["issuer"] == "BRB"
    assert [Decimal(p["value"]) for p in body["position"]] == [Decimal("1000.00"), Decimal("1000.00"), Decimal("1001.00")]
    assert body["fundamentals"] is None


@pytest.mark.asyncio
async def test_refresh_fundamentals_once_a_day(session, monkeypatch):
    from app.models.market_data import MarketFundamentals
    from app.providers import market_history
    from app.services import market_history_service

    calls: list[str] = []

    async def fake(symbol):
        calls.append(symbol)
        if symbol == "BAD":
            raise market_history.MarketHistoryError("boom")
        return {"trailingPE": 10.0}

    monkeypatch.setattr(market_history, "yahoo_fundamentals", fake)
    stats = await market_history_service.refresh_fundamentals(session, ["petr4.sa", "TD:ABCDEF12:2029-05-15", "BAD"])
    assert stats == {"symbols": 1, "failed": 1}
    assert sorted(calls) == ["BAD", "PETR4.SA"]
    row = (await session.execute(select(MarketFundamentals))).scalar_one()
    assert row.symbol == "PETR4.SA" and row.data == {"trailingPE": 10.0}

    calls.clear()
    await market_history_service.refresh_fundamentals(session, ["PETR4.SA"])
    assert calls == []  # already fetched today


def test_yahoo_fundamentals_keeps_known_fields(monkeypatch):
    import sys
    import types

    from app.providers import market_history

    class FakeTicker:
        def __init__(self, symbol):
            self.info = {
                "trailingPE": 5.25, "sector": "Energy", "longBusinessSummary": "x" * 2000,
                "somethingElse": 1, "beta": float("nan"), "isEsgPopulated": True,
            }

    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=FakeTicker))
    data = market_history._yahoo_fundamentals_sync("PETR4.SA")
    assert data["trailingPE"] == 5.25 and data["sector"] == "Energy"
    assert len(data["longBusinessSummary"]) == 700
    assert "somethingElse" not in data and "beta" not in data


async def test_asset_page_offers_trades_only_where_the_api_takes_them(
    client, auth_headers, session, test_user, test_workspace, test_connection
):
    """Fork: a synced B3 stock takes buys and sells by hand; a synced CDB doesn't."""
    stock = Asset(
        user_id=test_user.id, workspace_id=test_workspace.id, name="WEGE3", type="investment",
        currency="BRL", units=Decimal("100"), valuation_method="manual",
        connection_id=test_connection.id, source="test", external_id="h-wege",
    )
    cdb = Asset(
        user_id=test_user.id, workspace_id=test_workspace.id, name="CDB Banco X", type="investment",
        currency="BRL", units=Decimal("1"), valuation_method="manual",
        connection_id=test_connection.id, source="test", external_id="h-cdb",
    )
    session.add_all([stock, cdb])
    await session.commit()
    for asset, expected in ((stock, True), (cdb, False)):
        resp = await client.get(f"/api/investments/assets/{asset.id}", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["can_trade"] is expected, asset.name

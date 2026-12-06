"""Proventos: dividends, JCP, FII rendimentos and amortizations (fork).

Typed by hand, or written by ``detect_dividends`` from the dividends Yahoo
announces for a symbol times the units held the day before the ex date.
Detected rows are ``source="market"`` and stay editable; deleting one only
marks it dismissed, so the next run does not write it again.

Yahoo does not tell a dividend from JCP, nor the pay date: a detected B3
dividend is a ``dividend`` (``income`` for a FII) paid on its ex date, and the
holder can correct both.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.asset_income import INCOME_KINDS, AssetIncome
from app.models.asset_transaction import AssetTransaction
from app.models.asset_value import AssetValue
from app.schemas.investments import AssetIncomeCreate, AssetIncomeRead, AssetIncomeUpdate
from app.services import asset_service, market_history_service
from app.services.investment_classes import asset_class, is_investment, market_symbol
from app.services.portfolio_snapshot_service import uses_ledger

logger = logging.getLogger(__name__)

CENT = Decimal("0.01")
ZERO = Decimal("0")
# Days apart two ex dates of one holding can be and still be one payment
_SAME_EVENT_DAYS = 5


def _to_read(row: AssetIncome, asset: Optional[Asset]) -> AssetIncomeRead:
    return AssetIncomeRead(
        id=row.id,
        asset_id=row.asset_id,
        asset_name=asset.name if asset else None,
        ticker=(asset.ticker or market_symbol(asset)) if asset else None,
        asset_class=asset_class(asset) if asset else None,
        kind=row.kind,
        quantity=row.quantity,
        amount_per_unit=row.amount_per_unit,
        gross_amount=row.gross_amount,
        tax_withheld=row.tax_withheld,
        amount=row.amount,
        currency=row.currency,
        ex_date=row.ex_date,
        pay_date=row.pay_date,
        source=row.source,
        notes=row.notes,
    )


def _validate_kind(kind: str) -> None:
    if kind not in INCOME_KINDS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"kind must be one of: {', '.join(INCOME_KINDS)}",
        )


def _amounts(
    gross: Optional[Decimal], tax: Optional[Decimal], quantity: Optional[Decimal], per_unit: Optional[Decimal]
) -> tuple[Decimal, Decimal, Decimal]:
    if gross is None:
        if quantity is None or per_unit is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Give the gross amount, or the quantity and the amount per unit",
            )
        gross = quantity * per_unit
    gross = gross.quantize(CENT, rounding=ROUND_HALF_UP)
    tax = (tax or ZERO).quantize(CENT, rounding=ROUND_HALF_UP)
    if gross <= 0 or tax < 0 or tax > gross:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The gross amount must be positive and the tax between zero and it",
        )
    return gross, tax, gross - tax


async def _asset(session: AsyncSession, asset_id: uuid.UUID, workspace_id: uuid.UUID) -> Asset:
    asset = (
        await session.execute(select(Asset).where(Asset.id == asset_id, Asset.workspace_id == workspace_id))
    ).scalar_one_or_none()
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return asset


async def list_incomes(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    asset_id: Optional[uuid.UUID] = None,
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
) -> list[AssetIncomeRead]:
    query = (
        select(AssetIncome, Asset)
        .join(Asset, Asset.id == AssetIncome.asset_id)
        .where(AssetIncome.workspace_id == workspace_id, AssetIncome.dismissed.is_(False))
    )
    if asset_id is not None:
        query = query.where(AssetIncome.asset_id == asset_id)
    if group_id is not None:
        query = query.where(Asset.group_id == group_id)
    if start is not None:
        query = query.where(AssetIncome.pay_date >= start)
    if end is not None:
        query = query.where(AssetIncome.pay_date <= end)
    query = query.order_by(AssetIncome.pay_date.desc(), AssetIncome.created_at.desc())
    return [_to_read(row, asset) for row, asset in (await session.execute(query)).all()]


async def create_income(
    session: AsyncSession, workspace_id: uuid.UUID, data: AssetIncomeCreate
) -> AssetIncomeRead:
    _validate_kind(data.kind)
    asset = await _asset(session, data.asset_id, workspace_id)
    gross, tax, net = _amounts(data.gross_amount, data.tax_withheld, data.quantity, data.amount_per_unit)
    row = AssetIncome(
        workspace_id=workspace_id,
        asset_id=asset.id,
        kind=data.kind,
        quantity=data.quantity,
        amount_per_unit=data.amount_per_unit,
        gross_amount=gross,
        tax_withheld=tax,
        amount=net,
        currency=asset.currency,
        ex_date=data.ex_date,
        pay_date=data.pay_date,
        source="manual",
        notes=data.notes,
    )
    session.add(row)
    await session.commit()
    return _to_read(row, asset)


async def _row(session: AsyncSession, income_id: uuid.UUID, workspace_id: uuid.UUID) -> AssetIncome:
    row = (
        await session.execute(
            select(AssetIncome).where(
                AssetIncome.id == income_id,
                AssetIncome.workspace_id == workspace_id,
                AssetIncome.dismissed.is_(False),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provento not found")
    return row


async def update_income(
    session: AsyncSession, income_id: uuid.UUID, workspace_id: uuid.UUID, data: AssetIncomeUpdate
) -> AssetIncomeRead:
    row = await _row(session, income_id, workspace_id)
    fields = data.model_dump(exclude_unset=True)
    if "kind" in fields:
        _validate_kind(fields["kind"])
    quantity = fields.get("quantity", row.quantity)
    per_unit = fields.get("amount_per_unit", row.amount_per_unit)
    gross = fields.get("gross_amount")
    if gross is None and ("quantity" in fields or "amount_per_unit" in fields):
        gross = None  # recompute from the units
    elif gross is None:
        gross = row.gross_amount
    gross, tax, net = _amounts(gross, fields.get("tax_withheld", row.tax_withheld), quantity, per_unit)
    for key in ("kind", "quantity", "amount_per_unit", "ex_date", "pay_date", "notes"):
        if key in fields:
            setattr(row, key, fields[key])
    row.gross_amount, row.tax_withheld, row.amount = gross, tax, net
    await session.commit()
    asset = await session.get(Asset, row.asset_id)
    return _to_read(row, asset)


async def delete_income(session: AsyncSession, income_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    row = await _row(session, income_id, workspace_id)
    if row.source == "market":
        row.dismissed = True  # so detection does not bring it back
    else:
        await session.delete(row)
    await session.commit()


def _units_on(trades: list[AssetTransaction], day: date) -> Decimal:
    """Units the ledger held at the end of ``day``."""
    qty = ZERO
    for tx in sorted(trades, key=lambda t: (t.date, 0 if t.kind == "split" else 1)):
        if tx.date > day:
            break
        if tx.kind == "buy":
            qty += Decimal(tx.quantity)
        elif tx.kind == "sell":
            qty = max(ZERO, qty - Decimal(tx.quantity))
        elif tx.kind == "split" and tx.old_units and tx.new_units:
            qty = asset_service.split_units(
                qty, tx.old_units, tx.new_units, legacy_precision=bool(tx.legacy_quantity_precision)
            )
    return qty


def _snapshot_units(values: list[AssetValue], day: date) -> Optional[Decimal]:
    """Units a synced holding had on ``day``, from its last valuation with a unit price."""
    best: Optional[Decimal] = None
    for row in values:
        if row.date > day:
            break
        if row.price and row.price > 0 and row.amount and row.amount > 0:
            best = Decimal(row.amount) / Decimal(row.price)
    if best is None:
        return None
    # Brokers report whole shares; the price is rounded to 6 decimals
    rounded = best.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return rounded if abs(best - rounded) < Decimal("0.01") else best


async def detect_dividends(session: AsyncSession, workspace_id: uuid.UUID) -> int:
    """Write the proventos a workspace's holdings earned per the market data.

    For each holding with a market symbol and each announced dividend of that
    symbol: the units held at the end of the day before the ex date times the
    amount per share. Only for ex dates from the holding's first known units
    on, and never twice for the same holding and ex date (a dismissed one
    included).
    """
    assets = [
        a
        for a in (
            await session.execute(select(Asset).where(Asset.workspace_id == workspace_id))
        ).scalars()
        if is_investment(a) and market_symbol(a) and asset_class(a) not in ("treasury", "fixed_income")
    ]
    if not assets:
        return 0
    events = await market_history_service.dividends_for(session, {market_symbol(a) for a in assets})
    ids = [a.id for a in assets]
    trades: dict[uuid.UUID, list[AssetTransaction]] = defaultdict(list)
    for tx in (
        await session.execute(
            select(AssetTransaction).where(
                AssetTransaction.asset_id.in_(ids), AssetTransaction.kind.in_(("buy", "sell", "split"))
            )
        )
    ).scalars():
        trades[tx.asset_id].append(tx)
    values: dict[uuid.UUID, list[AssetValue]] = defaultdict(list)
    for row in (
        await session.execute(
            select(AssetValue).where(AssetValue.asset_id.in_(ids)).order_by(AssetValue.date, AssetValue.id)
        )
    ).scalars():
        values[row.asset_id].append(row)
    # Ex dates already recorded per holding. An imported provento carries the
    # data com, the day before Yahoo's ex date (more over a weekend or a
    # holiday), so a market event close to one is the same payment.
    existing: dict[uuid.UUID, list[date]] = defaultdict(list)
    for asset_id, ex in (
        await session.execute(
            select(AssetIncome.asset_id, AssetIncome.ex_date).where(
                AssetIncome.asset_id.in_(ids), AssetIncome.ex_date.is_not(None)
            )
        )
    ).all():
        existing[asset_id].append(ex)

    def recorded(asset_id: uuid.UUID, ex_date: date) -> bool:
        return any(abs((ex_date - known).days) <= _SAME_EVENT_DAYS for known in existing[asset_id])

    written = 0
    for asset in assets:
        symbol = market_symbol(asset)
        asset_trades = trades.get(asset.id, [])
        ledger = uses_ledger(asset, asset_trades) and any(t.kind == "buy" for t in asset_trades)
        first_known: Optional[date]
        if ledger:
            first_known = min(t.date for t in asset_trades if t.kind == "buy")
        else:
            dated = [v.date for v in values.get(asset.id, []) if v.price]
            first_known = min(dated) if dated else None
        if first_known is None:
            continue
        kind = "income" if asset_class(asset) == "fiis" else "dividend"
        for event in events.get(symbol, []):
            if recorded(asset.id, event.ex_date):
                continue
            day_before = event.ex_date - timedelta(days=1)
            if day_before < first_known:
                continue
            units = (
                _units_on(asset_trades, day_before)
                if ledger
                else _snapshot_units(values.get(asset.id, []), day_before)
            )
            if not units or units <= 0:
                continue
            per_unit = Decimal(event.amount)
            if event.currency and asset.currency and event.currency != asset.currency:
                continue  # a listing in another currency than the holding's
            gross = (units * per_unit).quantize(CENT, rounding=ROUND_HALF_UP)
            if gross <= 0:
                continue
            session.add(
                AssetIncome(
                    workspace_id=workspace_id,
                    asset_id=asset.id,
                    kind=kind,
                    quantity=units,
                    amount_per_unit=per_unit,
                    gross_amount=gross,
                    tax_withheld=ZERO,
                    amount=gross,
                    currency=asset.currency,
                    ex_date=event.ex_date,
                    pay_date=event.ex_date,
                    source="market",
                )
            )
            existing[asset.id].append(event.ex_date)
            written += 1
    if written:
        await session.commit()
    return written

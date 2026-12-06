"""The categories screen (fork): each category's spending or income in a month,
with the limits of categories, groups and the month's total.

Spending follows the budgets comparison, except that pending rows count too
(they are money already committed): rows dated up to today, by the
reporting date of the credit card accounting mode, split lines counted by
their own category, refunds netted out, transfers and ignored categories left
out, and only the user's share of a split. A group with `is_income` holds
income instead, read with the opposite sign.

Totals per group and for the month are left to the screen, because the person
can leave categories out of the analysis there.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy import and_, case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.models.budget import Budget
from app.models.category import Category
from app.models.category_group import CategoryGroup
from app.models.spending_limit import SpendingLimit
from app.models.transaction import Transaction
from app.schemas.category_overview import (
    CategoryLimitUpdate,
    CategoryOrderUpdate,
    OverviewCategory,
    OverviewGroup,
    CategoryOverview,
)
from app.services._query_filters import (
    counts_as_user_pnl,
    line_category_id,
    line_primary_or_amount,
    owner_split_offset_by_category,
    reporting_date_col,
    with_category_lines,
)
from app.services.admin_service import get_credit_card_accounting_mode
from app.services.budget_service import (
    _build_budget_map,
    _primary_currency,
    amount_in_currency,
)
from app.services.viewer_currency import viewer_currency


def _month_bounds(month: date) -> tuple[date, date]:
    start = month.replace(day=1)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start, end


def _prev_month(month_start: date) -> date:
    if month_start.month == 1:
        return month_start.replace(year=month_start.year - 1, month=12)
    return month_start.replace(month=month_start.month - 1)


async def _net_by_category(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    month_start: date,
    month_end: date,
    account_ids: Optional[list[uuid.UUID]],
) -> dict[str, Decimal]:
    """Debits minus credits per category in the month, in the viewer's currency."""
    primary_currency = await _primary_currency(session, user_id)
    viewer = await viewer_currency(session, primary_currency)
    accounting_mode = await get_credit_card_accounting_mode(session)
    report_date = reporting_date_col(accounting_mode)

    stmt = (
        with_category_lines(
            select(
                line_category_id(),
                func.sum(
                    case(
                        (Transaction.type == "debit", line_primary_or_amount(viewer)),
                        (Transaction.type == "credit", -line_primary_or_amount(viewer)),
                        else_=0,
                    )
                ),
            ).select_from(Transaction)
        )
        .where(
            Transaction.workspace_id == workspace_id,
            report_date >= month_start,
            report_date < month_end,
            report_date <= app_today(),
            line_category_id().isnot(None),
            # Pending charges count, as on Visor: money already committed
            Transaction.status.in_(("posted", "pending")),
            counts_as_user_pnl(line_category_id()),
        )
        .group_by(line_category_id())
    )
    if account_ids:
        stmt = stmt.where(Transaction.account_id.in_(account_ids))
    result = await session.execute(stmt)
    net: dict[str, Decimal] = {str(cat): total or Decimal("0") for cat, total in result.all()}

    # Only the user's share of their own splits counts. The offset cannot be
    # narrowed to accounts, so it applies to the unfiltered view only.
    if not account_ids:
        offsets = await owner_split_offset_by_category(
            session, user_id, month_start, month_end,
            use_effective_date=accounting_mode == "accrual",
            primary_currency=primary_currency,
            workspace_id=workspace_id,
            net_of_credits=True,
        )
        for cat_uuid, total in offsets.items():
            if cat_uuid is None:
                continue
            key = str(cat_uuid)
            net[key] = net.get(key, Decimal("0")) - Decimal(str(total))
    return net


async def _explicit_limits(
    session: AsyncSession, workspace_id: uuid.UUID, month_start: date
) -> dict[Optional[str], tuple[Optional[Decimal], Optional[str]]]:
    """group_id (None for the total) -> (amount, currency) in effect in the month."""
    latest = (
        select(
            SpendingLimit.group_id.label("group_id"),
            func.max(SpendingLimit.month).label("month"),
        )
        .where(SpendingLimit.workspace_id == workspace_id, SpendingLimit.month <= month_start)
        .group_by(SpendingLimit.group_id)
        .subquery()
    )
    rows = await session.execute(
        select(SpendingLimit).join(
            latest,
            and_(
                SpendingLimit.month == latest.c.month,
                # NULL = NULL is not true in SQL, so the total is matched apart
                func.coalesce(SpendingLimit.group_id, uuid.UUID(int=0))
                == func.coalesce(latest.c.group_id, uuid.UUID(int=0)),
            ),
        ).where(SpendingLimit.workspace_id == workspace_id)
    )
    return {
        (str(row.group_id) if row.group_id else None): (row.amount, row.currency)
        for row in rows.scalars().all()
    }


async def _to_primary(
    session: AsyncSession, entry, primary: str, month_start: date
) -> Optional[float]:
    if not entry:
        return None
    amount, currency = entry[0], entry[-1]
    if amount is None or amount <= 0:
        return None
    return float(await amount_in_currency(session, amount, currency, primary, month_start))


async def get_category_overview(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    month: date,
    account_ids: Optional[list[uuid.UUID]] = None,
) -> CategoryOverview:
    month_start, month_end = _month_bounds(month)
    prev_start = _prev_month(month_start)
    primary = await _primary_currency(session, user_id)

    groups = (
        await session.execute(
            select(CategoryGroup)
            .where(CategoryGroup.workspace_id == workspace_id)
            .order_by(CategoryGroup.position, CategoryGroup.name)
        )
    ).scalars().all()
    categories = (
        await session.execute(
            select(Category)
            .where(Category.workspace_id == workspace_id)
            .order_by(Category.position, Category.name)
        )
    ).scalars().all()

    net = await _net_by_category(session, workspace_id, user_id, month_start, month_end, account_ids)
    budgets = await _build_budget_map(session, workspace_id, month_start)
    prev_budgets = await _build_budget_map(session, workspace_id, prev_start)
    limits = await _explicit_limits(session, workspace_id, month_start)
    prev_limits = await _explicit_limits(session, workspace_id, prev_start)

    income_groups = {str(g.id) for g in groups if g.is_income}

    async def overview_category(cat: Category) -> OverviewCategory:
        key = str(cat.id)
        value = net.get(key, Decimal("0"))
        if cat.group_id and str(cat.group_id) in income_groups:
            value = -value
        return OverviewCategory(
            id=cat.id,
            name=cat.name,
            icon=cat.icon,
            color=cat.color,
            position=cat.position,
            is_hidden=cat.is_hidden,
            is_ignored=cat.is_ignored,
            treat_as_transfer=cat.treat_as_transfer,
            is_system=cat.is_system,
            group_id=cat.group_id,
            amount=float(max(value, Decimal("0"))),
            limit=await _to_primary(session, budgets.get(key), primary, month_start),
            prev_limit=await _to_primary(session, prev_budgets.get(key), primary, prev_start),
        )

    by_group: dict[Optional[str], list[OverviewCategory]] = {}
    for cat in categories:
        by_group.setdefault(str(cat.group_id) if cat.group_id else None, []).append(
            await overview_category(cat)
        )

    out_groups = []
    for group in groups:
        key = str(group.id)
        out_groups.append(
            OverviewGroup(
                id=group.id,
                name=group.name,
                icon=group.icon,
                color=group.color,
                position=group.position,
                is_hidden=group.is_hidden,
                is_income=group.is_income,
                is_system=group.is_system,
                limit=await _to_primary(session, limits.get(key), primary, month_start),
                prev_limit=await _to_primary(session, prev_limits.get(key), primary, prev_start),
                categories=by_group.get(key, []),
            )
        )

    return CategoryOverview(
        month=month_start,
        currency=primary,
        total_limit=await _to_primary(session, limits.get(None), primary, month_start),
        prev_total_limit=await _to_primary(session, prev_limits.get(None), primary, prev_start),
        groups=out_groups,
        ungrouped=by_group.get(None, []),
    )


async def set_limit(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    data: CategoryLimitUpdate,
) -> None:
    """Set (or end, with no amount) a limit from `data.month` on."""
    month_start = data.month.replace(day=1)
    currency = await _primary_currency(session, user_id)
    amount = data.amount if data.amount and data.amount > 0 else None

    if data.scope == "category":
        if data.id is None:
            raise ValueError("Category id is required")
        known = await session.scalar(
            select(Category.id).where(Category.id == data.id, Category.workspace_id == workspace_id)
        )
        if known is None:
            raise LookupError("Category not found")
        # A month-only override would hide the new value in this month
        await session.execute(
            delete(Budget).where(
                Budget.workspace_id == workspace_id,
                Budget.category_id == data.id,
                Budget.month == month_start,
            )
        )
        await session.flush()
        if amount is None:
            # Ends the limit only if an earlier one would carry into this month
            earlier = await _build_budget_map(session, workspace_id, month_start)
            if str(data.id) not in earlier:
                await session.commit()
                return
        session.add(
            Budget(
                user_id=user_id,
                workspace_id=workspace_id,
                category_id=data.id,
                amount=amount or Decimal("0"),
                currency=currency,
                month=month_start,
                is_recurring=True,
            )
        )
        await session.commit()
        return

    group_id = None
    if data.scope == "group":
        if data.id is None:
            raise ValueError("Group id is required")
        known = await session.scalar(
            select(CategoryGroup.id).where(
                CategoryGroup.id == data.id, CategoryGroup.workspace_id == workspace_id
            )
        )
        if known is None:
            raise LookupError("Category group not found")
        group_id = data.id

    match_group = (
        SpendingLimit.group_id == group_id if group_id else SpendingLimit.group_id.is_(None)
    )
    await session.execute(
        delete(SpendingLimit).where(
            SpendingLimit.workspace_id == workspace_id,
            SpendingLimit.month == month_start,
            match_group,
        )
    )
    await session.flush()
    if amount is None:
        earlier = await _explicit_limits(session, workspace_id, month_start)
        key = str(group_id) if group_id else None
        if earlier.get(key, (None,))[0] is None:
            await session.commit()
            return
    session.add(
        SpendingLimit(
            user_id=user_id,
            workspace_id=workspace_id,
            group_id=group_id,
            month=month_start,
            amount=amount,
            currency=currency,
        )
    )
    await session.commit()


async def set_order(
    session: AsyncSession, workspace_id: uuid.UUID, data: CategoryOrderUpdate
) -> None:
    """Save the order chosen in "Organizar": groups, and categories inside each."""

    async def apply(model, ids: Iterable[uuid.UUID]) -> None:
        rows = {
            row.id: row
            for row in (
                await session.execute(
                    select(model).where(model.workspace_id == workspace_id, model.id.in_(list(ids)))
                )
            ).scalars()
        }
        for position, row_id in enumerate(ids):
            if row_id in rows:
                rows[row_id].position = position

    if data.groups:
        await apply(CategoryGroup, data.groups)
    for ids in (data.categories or {}).values():
        await apply(Category, ids)
    await session.commit()

"""Tags (fork): the Tags tab of the categories screen.

A transaction carries a tag as a `#hashtag` in its notes (upstream Securo's
own convention). The `tags` table adds a colour and an icon, and keeps tags
that no transaction carries yet. Tags compare case-insensitively, as the
transactions filter does.
"""

import re
import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.models.tag import Tag
from app.models.transaction import Transaction
from app.schemas.tag import TagCreate, TagOverview, TagOverviewRow, TagUpdate
from app.services._query_filters import counts_as_user_pnl_row, reporting_date_col
from app.services.admin_service import get_credit_card_accounting_mode
from app.services.budget_service import _primary_currency
from app.services.transaction_service import (
    _TAG_CHAR_CLASS,
    _parse_hashtags,
    notes_with_tags_removed,
)
from app.services.viewer_currency import viewer_currency

_NAME = re.compile(rf"^{_TAG_CHAR_CLASS}+$")

DEFAULT_COLORS = [
    "#3B82F6", "#F59E0B", "#10B981", "#EF4444", "#8B5CF6",
    "#EC4899", "#14B8A6", "#F97316", "#6366F1", "#84CC16",
]


class TagNameError(ValueError):
    pass


class TagExistsError(ValueError):
    pass


def normalize_name(raw: str) -> str:
    name = raw.strip().lstrip("#").strip().replace(" ", "-")
    if not name or not _NAME.match(name) or len(name) > 60:
        raise TagNameError("A tag is letters, numbers, - and _, without spaces")
    return name


def _default_color(name: str) -> str:
    return DEFAULT_COLORS[sum(ord(c) for c in name.lower()) % len(DEFAULT_COLORS)]


def _tag_pattern(name: str) -> re.Pattern:
    return re.compile(rf"#{re.escape(name)}(?!{_TAG_CHAR_CLASS})", re.IGNORECASE)


async def _tagged_rows(session: AsyncSession, workspace_id: uuid.UUID, name: str):
    """Transactions whose notes carry `#name` (a wide ILIKE, then the exact regex)."""
    pattern = _tag_pattern(name)
    rows = (
        await session.execute(
            select(Transaction).where(
                Transaction.workspace_id == workspace_id,
                Transaction.notes.ilike(f"%#{name}%"),
            )
        )
    ).scalars().all()
    return [tx for tx in rows if tx.notes and pattern.search(tx.notes)]


async def get_tag(session: AsyncSession, workspace_id: uuid.UUID, name: str) -> Optional[Tag]:
    return await session.scalar(
        select(Tag).where(Tag.workspace_id == workspace_id, func.lower(Tag.name) == name.lower())
    )


async def get_tag_overview(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    month: date,
    account_ids: Optional[list[uuid.UUID]] = None,
) -> TagOverview:
    month_start = month.replace(day=1)
    month_end = (
        month_start.replace(year=month_start.year + 1, month=1)
        if month_start.month == 12
        else month_start.replace(month=month_start.month + 1)
    )
    primary = await _primary_currency(session, user_id)
    viewer = await viewer_currency(session, primary)
    report_date = reporting_date_col(await get_credit_card_accounting_mode(session))

    # name (lowercase) -> row; registered tags first, then any hashtag in use
    rows: dict[str, TagOverviewRow] = {}
    for tag in (
        await session.execute(select(Tag).where(Tag.workspace_id == workspace_id).order_by(Tag.name))
    ).scalars():
        rows[tag.name.lower()] = TagOverviewRow(
            name=tag.name, color=tag.color, icon=tag.icon, registered=True, amount=0, count=0
        )
    used = await session.execute(
        select(Transaction.notes).where(
            Transaction.workspace_id == workspace_id, Transaction.notes.like("%#%")
        )
    )
    for (notes,) in used:
        for raw in _parse_hashtags(notes):
            name = raw[1:]
            rows.setdefault(
                name.lower(),
                TagOverviewRow(
                    name=name, color=_default_color(name), icon="tag", registered=False, amount=0, count=0
                ),
            )

    amount_col = func.coalesce(viewer.amount(), Transaction.amount)
    filters = [
        Transaction.workspace_id == workspace_id,
        Transaction.notes.like("%#%"),
        report_date >= month_start,
        report_date < month_end,
        report_date <= app_today(),
        Transaction.status.in_(("posted", "pending")),
        # A tag marks the whole row, so a split row counts when any part does
        counts_as_user_pnl_row(),
    ]
    if account_ids:
        filters.append(Transaction.account_id.in_(account_ids))
    month_rows = await session.execute(
        select(
            Transaction.notes,
            case((Transaction.type == "credit", -amount_col), else_=amount_col),
        ).where(*filters)
    )
    total = Decimal("0")
    for notes, signed in month_rows:
        names = {raw[1:].lower() for raw in _parse_hashtags(notes)}
        if not names:
            continue
        value = Decimal(str(signed or 0))
        total += value
        for key in names:
            row = rows.get(key)
            if row is None:
                continue
            row.amount = float(Decimal(str(row.amount)) + value)
            row.count += 1

    tags = sorted(rows.values(), key=lambda r: (-r.amount, r.name.lower()))
    return TagOverview(month=month_start, currency=primary, total=float(total), tags=tags)


async def create_tag(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, data: TagCreate
) -> Tag:
    name = normalize_name(data.name)
    if await get_tag(session, workspace_id, name):
        raise TagExistsError("A tag with this name already exists")
    tag = Tag(
        workspace_id=workspace_id,
        user_id=user_id,
        name=name,
        color=data.color or _default_color(name),
        icon=data.icon or "tag",
    )
    session.add(tag)
    await session.commit()
    await session.refresh(tag)
    return tag


async def update_tag(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, name: str, data: TagUpdate
) -> Tag:
    """Change a tag; a new name is written into every transaction that carries it."""
    current = normalize_name(name)
    tag = await get_tag(session, workspace_id, current)
    new_name = normalize_name(data.name) if data.name else (tag.name if tag else current)

    if new_name.lower() != current.lower():
        other = await get_tag(session, workspace_id, new_name)
        if other is not None:
            raise TagExistsError("A tag with this name already exists")
    if new_name != current:
        pattern = _tag_pattern(current)
        for tx in await _tagged_rows(session, workspace_id, current):
            tx.notes = pattern.sub(f"#{new_name}", tx.notes)

    if tag is None:
        # A hashtag in use that was never registered gets its row now
        tag = Tag(workspace_id=workspace_id, user_id=user_id, name=new_name, color=_default_color(new_name), icon="tag")
        session.add(tag)
    tag.name = new_name
    if data.color:
        tag.color = data.color
    if data.icon:
        tag.icon = data.icon
    await session.commit()
    await session.refresh(tag)
    return tag


async def delete_tag(session: AsyncSession, workspace_id: uuid.UUID, name: str) -> int:
    """Delete a tag and take it off every transaction. Returns how many changed."""
    current = normalize_name(name)
    touched = 0
    for tx in await _tagged_rows(session, workspace_id, current):
        # Notes may spell it in another case; remove each spelling found
        spellings = {m.group(0) for m in _tag_pattern(current).finditer(tx.notes)}
        new_notes = notes_with_tags_removed(tx.notes, sorted(spellings))
        if new_notes != tx.notes:
            tx.notes = new_notes
            touched += 1
    tag = await get_tag(session, workspace_id, current)
    if tag is not None:
        await session.delete(tag)
    await session.commit()
    return touched

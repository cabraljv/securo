"""Fork: the categories screen (category overview, limits, order)."""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Transaction


def _month(offset: int = 0) -> str:
    today = date.today()
    index = today.year * 12 + today.month - 1 + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}-01"


async def _group(client: AsyncClient, headers, name: str, *, income: bool = False) -> str:
    response = await client.post(
        "/api/category-groups",
        json={"name": name, "is_income": income},
        headers=headers,
    )
    assert response.status_code == 201
    assert response.json()["is_income"] is income
    return response.json()["id"]


async def _move(client: AsyncClient, headers, category_id, group_id: str) -> None:
    response = await client.patch(
        f"/api/categories/{category_id}", json={"group_id": group_id}, headers=headers
    )
    assert response.status_code == 200


async def _overview(client: AsyncClient, headers, month: str | None = None, **params):
    response = await client.get(
        "/api/category-overview", params={"month": month or _month(), **params}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def _find(overview, category_id):
    for group in overview["groups"]:
        for cat in group["categories"]:
            if cat["id"] == str(category_id):
                return cat
    for cat in overview["ungrouped"]:
        if cat["id"] == str(category_id):
            return cat
    raise AssertionError(f"category {category_id} not in overview")


def _group_of(overview, group_id):
    return next(g for g in overview["groups"] if g["id"] == group_id)


@pytest.mark.asyncio
async def test_overview_spending_and_income(
    client: AsyncClient, auth_headers, test_transactions, test_categories
):
    food, transport, salary = test_categories
    expenses = await _group(client, auth_headers, "Day to day")
    income = await _group(client, auth_headers, "Income", income=True)
    await _move(client, auth_headers, food.id, expenses)
    await _move(client, auth_headers, transport.id, expenses)
    await _move(client, auth_headers, salary.id, income)

    overview = await _overview(client, auth_headers)

    assert _find(overview, food.id)["amount"] == 45.0
    assert _find(overview, transport.id)["amount"] == 25.5
    # Income groups read credits as positive
    assert _find(overview, salary.id)["amount"] == 8000.0
    assert _group_of(overview, income)["is_income"] is True
    assert _group_of(overview, expenses)["is_income"] is False


@pytest.mark.asyncio
async def test_overview_counts_pending_and_filters_accounts(
    client: AsyncClient, session: AsyncSession, auth_headers, test_transactions, test_categories, test_account
):
    food = test_categories[0]
    session.add(
        Transaction(
            id=uuid.uuid4(),
            user_id=test_account.user_id,
            account_id=test_account.id,
            category_id=food.id,
            description="PENDING MARKET",
            amount=Decimal("10.00"),
            date=date.today().replace(day=1),
            type="debit",
            status="pending",
            source="manual",
            currency="BRL",
            created_at=datetime.now(timezone.utc),
        )
    )
    await session.commit()

    overview = await _overview(client, auth_headers)
    assert _find(overview, food.id)["amount"] == 55.0

    other = await _overview(client, auth_headers, account_ids=str(uuid.uuid4()))
    assert _find(other, food.id)["amount"] == 0.0

    same = await _overview(client, auth_headers, account_ids=str(test_account.id))
    assert _find(same, food.id)["amount"] == 55.0


@pytest.mark.asyncio
async def test_group_limit_carries_forward_until_removed(
    client: AsyncClient, auth_headers, test_categories
):
    group = await _group(client, auth_headers, "Housing")
    this_month, next_month, prev_month = _month(), _month(1), _month(-1)

    response = await client.put(
        "/api/category-overview/limits",
        json={"scope": "group", "id": group, "month": this_month, "amount": "2800"},
        headers=auth_headers,
    )
    assert response.status_code == 204

    assert _group_of(await _overview(client, auth_headers, this_month), group)["limit"] == 2800.0
    assert _group_of(await _overview(client, auth_headers, prev_month), group)["limit"] is None
    later = _group_of(await _overview(client, auth_headers, next_month), group)
    assert later["limit"] == 2800.0
    assert later["prev_limit"] == 2800.0

    # Removing it next month keeps this month's
    response = await client.put(
        "/api/category-overview/limits",
        json={"scope": "group", "id": group, "month": next_month, "amount": None},
        headers=auth_headers,
    )
    assert response.status_code == 204
    assert _group_of(await _overview(client, auth_headers, next_month), group)["limit"] is None
    assert _group_of(await _overview(client, auth_headers, this_month), group)["limit"] == 2800.0

    # Setting it again in the same month replaces the row
    for amount in ("3000", "3100"):
        response = await client.put(
            "/api/category-overview/limits",
            json={"scope": "group", "id": group, "month": this_month, "amount": amount},
            headers=auth_headers,
        )
        assert response.status_code == 204
    assert _group_of(await _overview(client, auth_headers, this_month), group)["limit"] == 3100.0


@pytest.mark.asyncio
async def test_total_limit(client: AsyncClient, auth_headers, test_categories):
    response = await client.put(
        "/api/category-overview/limits",
        json={"scope": "total", "month": _month(), "amount": "8865"},
        headers=auth_headers,
    )
    assert response.status_code == 204
    overview = await _overview(client, auth_headers)
    assert overview["total_limit"] == 8865.0
    assert overview["prev_total_limit"] is None
    assert (await _overview(client, auth_headers, _month(1)))["prev_total_limit"] == 8865.0


@pytest.mark.asyncio
async def test_category_limit_is_a_recurring_budget(client: AsyncClient, auth_headers, test_categories):
    food = test_categories[0]
    response = await client.put(
        "/api/category-overview/limits",
        json={"scope": "category", "id": str(food.id), "month": _month(), "amount": "600"},
        headers=auth_headers,
    )
    assert response.status_code == 204
    assert _find(await _overview(client, auth_headers), food.id)["limit"] == 600.0
    assert _find(await _overview(client, auth_headers, _month(2)), food.id)["limit"] == 600.0

    budgets = (await client.get("/api/budgets", params={"month": _month()}, headers=auth_headers)).json()
    assert any(b["category_id"] == str(food.id) and b["is_recurring"] for b in budgets)

    response = await client.put(
        "/api/category-overview/limits",
        json={"scope": "category", "id": str(food.id), "month": _month(1), "amount": None},
        headers=auth_headers,
    )
    assert response.status_code == 204
    assert _find(await _overview(client, auth_headers, _month(1)), food.id)["limit"] is None
    assert _find(await _overview(client, auth_headers), food.id)["limit"] == 600.0


@pytest.mark.asyncio
async def test_limit_of_unknown_target(client: AsyncClient, auth_headers):
    for scope in ("group", "category"):
        response = await client.put(
            "/api/category-overview/limits",
            json={"scope": scope, "id": str(uuid.uuid4()), "month": _month(), "amount": "1"},
            headers=auth_headers,
        )
        assert response.status_code == 404
    response = await client.put(
        "/api/category-overview/limits",
        json={"scope": "group", "month": _month(), "amount": "1"},
        headers=auth_headers,
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_order(client: AsyncClient, auth_headers, test_categories):
    first = await _group(client, auth_headers, "First")
    second = await _group(client, auth_headers, "Second")
    for cat in test_categories:
        await _move(client, auth_headers, cat.id, first)

    reversed_ids = [str(c.id) for c in reversed(test_categories)]
    response = await client.put(
        "/api/category-overview/order",
        json={"groups": [second, first], "categories": {first: reversed_ids}},
        headers=auth_headers,
    )
    assert response.status_code == 204

    overview = await _overview(client, auth_headers)
    positions = {g["id"]: g["position"] for g in overview["groups"]}
    assert positions[second] < positions[first]
    cats = sorted(_group_of(overview, first)["categories"], key=lambda c: c["position"])
    assert [c["id"] for c in cats] == reversed_ids

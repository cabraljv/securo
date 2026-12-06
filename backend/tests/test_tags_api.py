"""Fork: tags (hashtags in notes, plus a colour and icon per tag)."""

from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


def _month() -> str:
    return date.today().replace(day=1).isoformat()


async def _overview(client: AsyncClient, headers):
    response = await client.get("/api/tags/overview", params={"month": _month()}, headers=headers)
    assert response.status_code == 200, response.text
    return {row["name"].lower(): row for row in response.json()["tags"]}, response.json()


@pytest.mark.asyncio
async def test_overview_counts_hashtags_in_notes(
    client: AsyncClient, session: AsyncSession, auth_headers, test_transactions
):
    uber, ifood, salary = test_transactions[0], test_transactions[1], test_transactions[2]
    uber.notes = "work trip #Viagem"
    ifood.notes = "#viagem #food"
    salary.notes = "#viagem"
    await session.commit()

    tags, body = await _overview(client, auth_headers)
    assert tags["viagem"]["count"] == 3
    # 25.50 + 45.00 spent, 8000 received
    assert tags["viagem"]["amount"] == pytest.approx(25.5 + 45 - 8000)
    assert tags["food"]["amount"] == pytest.approx(45)
    assert tags["food"]["registered"] is False
    # Each transaction once in the total
    assert body["total"] == pytest.approx(25.5 + 45 - 8000)


@pytest.mark.asyncio
async def test_create_rename_and_delete(
    client: AsyncClient, session: AsyncSession, auth_headers, test_transactions
):
    response = await client.post(
        "/api/tags", json={"name": "#Aniversario", "color": "#EC4899"}, headers=auth_headers
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Aniversario"
    duplicate = await client.post("/api/tags", json={"name": "aniversario"}, headers=auth_headers)
    assert duplicate.status_code == 409
    bad = await client.post("/api/tags", json={"name": "two words!"}, headers=auth_headers)
    assert bad.status_code == 400

    tags, _ = await _overview(client, auth_headers)
    assert tags["aniversario"]["registered"] is True
    assert tags["aniversario"]["count"] == 0

    tx = test_transactions[0]
    tx.notes = "gift #aniversario #aniversario2"
    await session.commit()

    response = await client.patch(
        "/api/tags/Aniversario", json={"name": "Festa", "icon": "cake"}, headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json() == {"name": "Festa", "color": "#EC4899", "icon": "cake"}
    await session.refresh(tx)
    # The other tag that starts the same is left alone
    assert tx.notes == "gift #Festa #aniversario2"

    response = await client.delete("/api/tags/festa", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["updated"] == 1
    await session.refresh(tx)
    assert tx.notes == "gift #aniversario2"
    tags, _ = await _overview(client, auth_headers)
    assert "festa" not in tags
    assert "aniversario2" in tags

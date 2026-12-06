"""Investments tab (fork): portfolio evolution, returns against indices, holdings by class, proventos.

Inside the assets module: the same holdings, the same permission. Reads take
``currency`` (BRL or USD), an optional ``start``/``end`` and ``group_id``.
"""

import uuid
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.module_gate import require_module
from app.core.workspace_context import WorkspaceContext, current_workspace, current_writable_workspace
from app.schemas.investments import (
    AllocationRead,
    AssetAnalyticsRead,
    AssetIncomeCreate,
    AssetIncomeRead,
    AssetIncomeUpdate,
    EvolutionRead,
    HoldingsRead,
    IncomeRead,
    InvestmentsSummary,
    MonthlyReturnsRead,
    RebuildRead,
    ReturnsRead,
)
from app.services import asset_analytics_service, income_service, investments_service
from app.services.module_service import ModuleId

router = APIRouter(
    prefix="/api/investments",
    tags=["investments"],
    dependencies=[Depends(require_module(ModuleId.ASSETS))],
)

Currency = Literal["BRL", "USD"]


@router.get("/summary", response_model=InvestmentsSummary)
async def get_summary(
    currency: Currency = "BRL",
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> InvestmentsSummary:
    await investments_service.ensure_fresh(session, ctx.id)
    return await investments_service.summary(
        session, ctx.id, currency, start=start, end=end, group_id=group_id
    )


@router.get("/evolution", response_model=EvolutionRead)
async def get_evolution(
    currency: Currency = "BRL",
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    granularity: Literal["month", "day"] = "month",
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> EvolutionRead:
    await investments_service.ensure_fresh(session, ctx.id)
    return await investments_service.evolution(
        session, ctx.id, currency, start=start, end=end, group_id=group_id, granularity=granularity
    )


@router.get("/returns", response_model=ReturnsRead)
async def get_returns(
    currency: Currency = "BRL",
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    indices: Optional[str] = Query(default=None, description="Comma-separated: CDI,SELIC,IPCA,IBOV,IFIX,SPX,USD"),
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> ReturnsRead:
    await investments_service.ensure_fresh(session, ctx.id)
    codes = [c.strip().upper() for c in indices.split(",") if c.strip()] if indices else None
    return await investments_service.returns(
        session, ctx.id, currency, start=start, end=end, group_id=group_id, indices=codes
    )


@router.get("/monthly-returns", response_model=MonthlyReturnsRead)
async def get_monthly_returns(
    currency: Currency = "BRL",
    group_id: Optional[uuid.UUID] = None,
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> MonthlyReturnsRead:
    await investments_service.ensure_fresh(session, ctx.id)
    return await investments_service.monthly_returns(session, ctx.id, currency, group_id=group_id)


@router.get("/allocation", response_model=AllocationRead)
async def get_allocation(
    currency: Currency = "BRL",
    group_id: Optional[uuid.UUID] = None,
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> AllocationRead:
    return await investments_service.allocation(session, ctx.id, currency, group_id=group_id)


@router.get("/holdings", response_model=HoldingsRead)
async def get_holdings(
    currency: Currency = "BRL",
    group_id: Optional[uuid.UUID] = None,
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> HoldingsRead:
    return await investments_service.holdings(session, ctx.id, currency, group_id=group_id)


@router.get("/assets/{asset_id}", response_model=AssetAnalyticsRead)
async def get_asset_analytics(
    asset_id: uuid.UUID,
    currency: Currency = "BRL",
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> AssetAnalyticsRead:
    """One holding's page: position, price history, returns, risk, proventos and fundamentals."""
    return await asset_analytics_service.analytics(session, ctx.id, asset_id, currency)


@router.get("/income", response_model=IncomeRead)
async def get_income(
    currency: Currency = "BRL",
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> IncomeRead:
    return await investments_service.income(
        session, ctx.id, currency, start=start, end=end, group_id=group_id
    )


@router.get("/incomes", response_model=list[AssetIncomeRead])
async def list_incomes(
    asset_id: Optional[uuid.UUID] = None,
    start: Optional[date] = None,
    end: Optional[date] = None,
    group_id: Optional[uuid.UUID] = None,
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> list[AssetIncomeRead]:
    return await income_service.list_incomes(
        session, ctx.id, asset_id=asset_id, start=start, end=end, group_id=group_id
    )


@router.post("/incomes", response_model=AssetIncomeRead, status_code=status.HTTP_201_CREATED)
async def create_income(
    data: AssetIncomeCreate,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> AssetIncomeRead:
    return await income_service.create_income(session, ctx.id, data)


@router.patch("/incomes/{income_id}", response_model=AssetIncomeRead)
async def update_income(
    income_id: uuid.UUID,
    data: AssetIncomeUpdate,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> AssetIncomeRead:
    return await income_service.update_income(session, income_id, ctx.id, data)


@router.delete("/incomes/{income_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_income(
    income_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> None:
    await income_service.delete_income(session, income_id, ctx.id)


@router.post("/rebuild", response_model=RebuildRead)
async def rebuild(
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> RebuildRead:
    """Detect proventos from the stored market data and rewrite the snapshots now."""
    detected = await income_service.detect_dividends(session, ctx.id)
    rows = await investments_service.ensure_fresh(session, ctx.id, force=True)
    return RebuildRead(rows=rows, dividends_detected=detected)

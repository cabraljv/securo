"""Categories screen (fork): spending per category with limits, limits, order."""

import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.app_clock import app_today
from app.core.database import get_async_session
from app.core.workspace_context import (
    WorkspaceContext,
    current_workspace,
    current_writable_workspace,
)
from app.schemas.category_overview import (
    CategoryLimitUpdate,
    CategoryOrderUpdate,
    CategoryOverview,
)
from app.services import category_overview_service

router = APIRouter(prefix="/api/category-overview", tags=["categories"])


@router.get("", response_model=CategoryOverview)
async def get_overview(
    month: Optional[date] = Query(None),
    account_ids: Optional[List[uuid.UUID]] = Query(None),
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
):
    return await category_overview_service.get_category_overview(
        session, ctx.workspace.id, ctx.user_id, month or app_today(), account_ids
    )


@router.put("/limits", status_code=status.HTTP_204_NO_CONTENT)
async def set_limit(
    data: CategoryLimitUpdate,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
):
    try:
        await category_overview_service.set_limit(session, ctx.workspace.id, ctx.user_id, data)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.put("/order", status_code=status.HTTP_204_NO_CONTENT)
async def set_order(
    data: CategoryOrderUpdate,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
):
    await category_overview_service.set_order(session, ctx.workspace.id, data)

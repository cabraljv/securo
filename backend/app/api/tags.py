"""Tags (fork): the Tags tab of the categories screen."""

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
from app.schemas.tag import TagCreate, TagOverview, TagRead, TagUpdate
from app.services import tag_service

router = APIRouter(prefix="/api/tags", tags=["tags"])


def _http(error: ValueError) -> HTTPException:
    code = status.HTTP_409_CONFLICT if isinstance(error, tag_service.TagExistsError) else status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=str(error))


@router.get("/overview", response_model=TagOverview)
async def overview(
    month: Optional[date] = Query(None),
    account_ids: Optional[List[uuid.UUID]] = Query(None),
    ctx: WorkspaceContext = Depends(current_workspace),
    session: AsyncSession = Depends(get_async_session),
):
    return await tag_service.get_tag_overview(
        session, ctx.workspace.id, ctx.user_id, month or app_today(), account_ids
    )


@router.post("", response_model=TagRead, status_code=status.HTTP_201_CREATED)
async def create(
    data: TagCreate,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
):
    try:
        return await tag_service.create_tag(session, ctx.workspace.id, ctx.user_id, data)
    except ValueError as e:
        raise _http(e)


@router.patch("/{name}", response_model=TagRead)
async def update(
    name: str,
    data: TagUpdate,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
):
    try:
        return await tag_service.update_tag(session, ctx.workspace.id, ctx.user_id, name, data)
    except ValueError as e:
        raise _http(e)


@router.delete("/{name}")
async def delete(
    name: str,
    ctx: WorkspaceContext = Depends(current_writable_workspace),
    session: AsyncSession = Depends(get_async_session),
) -> dict:
    try:
        updated = await tag_service.delete_tag(session, ctx.workspace.id, name)
    except ValueError as e:
        raise _http(e)
    return {"updated": updated}

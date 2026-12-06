"""Schemas of the categories screen (fork)."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field


class OverviewCategory(BaseModel):
    id: uuid.UUID
    name: str
    icon: str
    color: str
    position: int = 0
    is_hidden: bool = False
    is_ignored: bool = False
    treat_as_transfer: bool = False
    is_system: bool = False
    group_id: Optional[uuid.UUID] = None
    # Spending (or income, in an income group) in the month, never negative
    amount: float
    limit: Optional[float] = None
    prev_limit: Optional[float] = None


class OverviewGroup(BaseModel):
    id: uuid.UUID
    name: str
    icon: str
    color: str
    position: int = 0
    is_hidden: bool = False
    is_income: bool = False
    is_system: bool = False
    # The group's own limit; the screen falls back to its categories' sum
    limit: Optional[float] = None
    prev_limit: Optional[float] = None
    categories: list[OverviewCategory] = []


class CategoryOverview(BaseModel):
    month: date
    currency: str
    total_limit: Optional[float] = None
    prev_total_limit: Optional[float] = None
    groups: list[OverviewGroup]
    ungrouped: list[OverviewCategory] = []


class CategoryLimitUpdate(BaseModel):
    scope: Literal["category", "group", "total"]
    id: Optional[uuid.UUID] = None
    month: date
    # Empty or zero ends the limit from this month on
    amount: Optional[Decimal] = Field(None, ge=0, le=Decimal("999999999999.99"))


class CategoryOrderUpdate(BaseModel):
    groups: Optional[list[uuid.UUID]] = None
    # group id -> its categories in order
    categories: Optional[dict[str, list[uuid.UUID]]] = None

"""Tags (fork)."""

from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.category import ICON_MAX_LENGTH

_COLOR = r"^#[0-9A-Fa-f]{6}$"


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=61)
    color: Optional[str] = Field(None, pattern=_COLOR)
    icon: Optional[str] = Field(None, max_length=ICON_MAX_LENGTH)


class TagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=61)
    color: Optional[str] = Field(None, pattern=_COLOR)
    icon: Optional[str] = Field(None, max_length=ICON_MAX_LENGTH)


class TagRead(BaseModel):
    name: str
    color: str
    icon: str

    model_config = ConfigDict(from_attributes=True)


class TagOverviewRow(BaseModel):
    name: str
    color: str
    icon: str
    # False for a hashtag in use that was never given a colour of its own
    registered: bool
    # Spending (debits minus credits) of the month's transactions with the tag
    amount: float
    count: int


class TagOverview(BaseModel):
    month: date
    currency: str
    # A transaction with two tags counts once here
    total: float
    tags: list[TagOverviewRow]

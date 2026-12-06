"""Tags of a workspace (fork).

A transaction is tagged by a `#hashtag` in its notes, as upstream Securo does,
so filters and bulk add/remove keep working. This table only gives a tag a
colour and an icon, and lets a tag exist before any transaction carries it.
`name` has no leading `#`.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (Index("uq_tags_workspace_name", "workspace_id", "name", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    color: Mapped[str] = mapped_column(String(7), default="#6B7280")
    icon: Mapped[str] = mapped_column(String(50), default="tag")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


TokenStatus = Literal[
    "waiting",
    "serving",
    "completed",
    "skipped",
    "cancelled",
]


class WalkInTokenCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_name: str = Field(min_length=1, max_length=150)
    customer_phone: str | None = Field(default=None, max_length=20)


class TokenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_queue_id: UUID
    token_number: int
    customer_name: str
    customer_phone: str | None
    status: TokenStatus
    called_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

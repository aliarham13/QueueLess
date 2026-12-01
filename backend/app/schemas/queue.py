
from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


QueueStatus = Literal[
    "scheduled",
    "active",
    "paused",
    "completed",
    "ended",
    "cancelled",
]


class QueueScheduleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)

    schedule_type: Literal["recurring", "one_time"]

    timezone: str = Field(min_length=1, max_length=64)

    # Recurring schedule configuration.
    effective_from: date | None = None
    effective_until: date | None = None
    days_of_week: list[int] | None = Field(
        default=None,
        min_length=1,
        max_length=7,
    )
    start_time: time | None = None
    end_time: time | None = None

    # One-time schedule configuration.
    one_time_starts_at: datetime | None = None
    one_time_ends_at: datetime | None = None


class QueueScheduleUpdateRequest(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    timezone: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
    )

    # Recurring schedule configuration.
    effective_from: date | None = None
    effective_until: date | None = None
    days_of_week: list[int] | None = Field(
        default=None,
        min_length=1,
        max_length=7,
    )
    start_time: time | None = None
    end_time: time | None = None

    # One-time schedule configuration.
    one_time_starts_at: datetime | None = None
    one_time_ends_at: datetime | None = None


class QueueScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    business_id: UUID
    name: str
    schedule_type: Literal["recurring", "one_time"]
    timezone: str

    effective_from: date | None
    effective_until: date | None
    days_of_week: list[int] | None
    start_time: time | None
    end_time: time | None

    one_time_starts_at: datetime | None
    one_time_ends_at: datetime | None

    is_active: bool
    revoked_at: datetime | None

    created_at: datetime
    updated_at: datetime


class QueueTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(
        default=None,
        max_length=5000,
    )


class QueueTemplateUpdateRequest(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )
    description: str | None = Field(
        default=None,
        max_length=5000,
    )


class QueueTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    business_id: UUID
    schedule_id: UUID
    name: str
    description: str | None

    is_active: bool
    deactivated_at: datetime | None
    revoked_at: datetime | None

    created_at: datetime
    updated_at: datetime


class QueueSessionUpdateRequest(BaseModel):
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class QueueSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    business_id: UUID
    schedule_id: UUID
    session_date: date

    starts_at: datetime
    ends_at: datetime

    status: QueueStatus

    started_at: datetime | None
    completed_at: datetime | None
    ended_at: datetime | None
    ended_reason: str | None

    created_at: datetime
    updated_at: datetime


class SessionQueueUpdateRequest(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    starts_at: datetime | None = None
    ends_at: datetime | None = None


class SessionQueueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    business_id: UUID
    session_id: UUID
    queue_template_id: UUID

    name: str
    description: str | None

    starts_at: datetime
    ends_at: datetime

    status: QueueStatus

    started_at: datetime | None
    completed_at: datetime | None
    ended_at: datetime | None
    ended_reason: str | None

    created_at: datetime
    updated_at: datetime


class EndQueueRequest(BaseModel):
    reason: str = Field(
        min_length=1,
        max_length=2000,
    )

class PublicQueueResponse(BaseModel):
    business_name: str
    queue_name: str
    description: str | None

    status: Literal[
        "scheduled",
        "active",
        "paused",
        "completed",
        "ended",
        "cancelled",
        "unavailable",
    ]

    session_date: date | None
    starts_at: datetime | None
    ends_at: datetime | None

    currently_serving_token: int | None
    waiting_count: int

    is_accepting_customers: bool
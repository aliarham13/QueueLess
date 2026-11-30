
from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class QueueSchedule(Base):
    __tablename__ = "queue_schedules"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "business_id",
            name="queue_schedules_id_business_id_key",
        ),
        CheckConstraint(
            "schedule_type IN ('recurring', 'one_time')",
            name="schedule_type_valid",
        ),
        CheckConstraint(
            """
            (
                schedule_type = 'recurring'
                AND effective_from IS NOT NULL
                AND days_of_week IS NOT NULL
                AND start_time IS NOT NULL
                AND end_time IS NOT NULL
                AND one_time_starts_at IS NULL
                AND one_time_ends_at IS NULL
            )
            OR
            (
                schedule_type = 'one_time'
                AND one_time_starts_at IS NOT NULL
                AND one_time_ends_at IS NOT NULL
                AND days_of_week IS NULL
                AND start_time IS NULL
                AND end_time IS NULL
                AND effective_from IS NULL
                AND effective_until IS NULL
            )
            """,
            name="schedule_configuration_valid",
        ),
        CheckConstraint(
            """
            effective_until IS NULL
            OR effective_until >= effective_from
            """,
            name="schedule_effective_dates_valid",
        ),
        CheckConstraint(
            """
            one_time_ends_at IS NULL
            OR one_time_ends_at > one_time_starts_at
            """,
            name="one_time_schedule_times_valid",
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    schedule_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # Recurring schedule configuration.
    effective_from: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    effective_until: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    days_of_week: Mapped[list[int] | None] = mapped_column(
        ARRAY(Integer),
        nullable=True,
    )

    start_time: Mapped[time | None] = mapped_column(
        Time,
        nullable=True,
    )

    end_time: Mapped[time | None] = mapped_column(
        Time,
        nullable=True,
    )

    # One-time schedule configuration.
    one_time_starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    one_time_ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class QueueTemplate(Base):
    __tablename__ = "queue_templates"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "business_id",
            name="queue_templates_id_business_id_key",
        ),
        ForeignKeyConstraint(
            ["schedule_id", "business_id"],
            ["queue_schedules.id", "queue_schedules.business_id"],
            ondelete="RESTRICT",
            name="queue_templates_schedule_business_fk",
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    schedule_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )

    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class QueueSession(Base):
    __tablename__ = "queue_sessions"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "business_id",
            name="queue_sessions_id_business_id_key",
        ),
        UniqueConstraint(
            "schedule_id",
            "session_date",
            name="queue_sessions_schedule_date_key",
        ),
        ForeignKeyConstraint(
            ["schedule_id", "business_id"],
            ["queue_schedules.id", "queue_schedules.business_id"],
            ondelete="RESTRICT",
            name="queue_sessions_schedule_business_fk",
        ),
        CheckConstraint(
            """
            status IN (
                'scheduled',
                'active',
                'paused',
                'completed',
                'ended',
                'cancelled'
            )
            """,
            name="queue_session_status_valid",
        ),
        CheckConstraint(
            "ends_at > starts_at",
            name="queue_session_times_valid",
        ),
        CheckConstraint(
            """
            status != 'ended'
            OR (
                ended_at IS NOT NULL
                AND ended_reason IS NOT NULL
                AND length(trim(ended_reason)) > 0
            )
            """,
            name="queue_session_ended_reason_required",
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    schedule_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    session_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="scheduled",
        server_default="scheduled",
        nullable=False,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ended_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )


class SessionQueue(Base):
    __tablename__ = "session_queues"

    __table_args__ = (
         UniqueConstraint(
            "session_id",
            "queue_template_id",
            name="session_queues_session_template_key",
        ),
        UniqueConstraint(
            "id",
            "business_id",
            name="session_queues_id_business_id_key",
        ),
        ForeignKeyConstraint(
            ["session_id", "business_id"],
            ["queue_sessions.id", "queue_sessions.business_id"],
            ondelete="RESTRICT",
            name="session_queues_session_business_fk",
        ),
        ForeignKeyConstraint(
            ["queue_template_id", "business_id"],
            ["queue_templates.id", "queue_templates.business_id"],
            ondelete="RESTRICT",
            name="session_queues_template_business_fk",
        ),
        CheckConstraint(
            """
            status IN (
                'scheduled',
                'active',
                'paused',
                'completed',
                'ended',
                'cancelled'
            )
            """,
            name="session_queue_status_valid",
        ),
        CheckConstraint(
            "ends_at > starts_at",
            name="session_queue_times_valid",
        ),
        CheckConstraint(
            """
            status != 'ended'
            OR (
                ended_at IS NOT NULL
                AND ended_reason IS NOT NULL
                AND length(trim(ended_reason)) > 0
            )
            """,
            name="session_queue_ended_reason_required",
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    queue_template_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    # Snapshot of the queue definition at session creation.
    # Historical sessions should not change when a template is edited.
    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="scheduled",
        server_default="scheduled",
        nullable=False,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ended_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

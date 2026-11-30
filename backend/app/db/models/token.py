
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class Token(Base):
    __tablename__ = "tokens"

    __table_args__ = (
        UniqueConstraint(
            "session_queue_id",
            "token_number",
            name="tokens_session_queue_number_key",
        ),
        CheckConstraint(
            """
            status IN (
                'waiting',
                'serving',
                'completed',
                'skipped',
                'cancelled'
            )
            """,
            name="token_status_valid",
        ),
        CheckConstraint(
            "token_number > 0",
            name="token_number_positive",
        ),
        CheckConstraint(
            """
            customer_id IS NULL
            OR customer_phone IS NULL
            """,
            name="token_customer_phone_separation",
        ),
        Index(
            "tokens_one_serving_per_session_queue",
            "session_queue_id",
            unique=True,
            postgresql_where=text("status = 'serving'"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    session_queue_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("session_queues.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    token_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    customer_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    customer_phone: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="waiting",
        server_default="waiting",
        nullable=False,
    )

    called_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class Customer(Base):
    __tablename__ = "customers"

    __table_args__ = (
        UniqueConstraint(
            "email",
            name="customers_email_key",
        ),
        UniqueConstraint(
            "phone_number",
            name="customers_phone_number_key",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    phone_number: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    phone_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class CustomerEmailVerification(Base):
    __tablename__ = "customer_email_verifications"

    __table_args__ = (
        UniqueConstraint(
            "token_hash",
             name="customer_email_verifications_token_hash_key",
        ),
        UniqueConstraint(
            "email",
            name="customer_email_verifications_email_key",
        ),
        CheckConstraint(
            "daily_send_count >= 0",
            name="customer_email_verifications_daily_send_count_nonnegative",
        ),
        CheckConstraint(
            "daily_send_count <= 5",
            name="customer_email_verifications_daily_send_count_limit",
        ),
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    customer_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    last_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    daily_send_count: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default="0",
    )

    daily_send_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class CustomerSession(Base):
    __tablename__ = "customer_sessions"

    __table_args__ = (
        Index(
            "ix_customer_sessions_customer_id",
            "customer_id",
        ),
        Index(
            "ix_customer_sessions_expires_at",
            "expires_at",
        ),
        Index(
            "ix_customer_sessions_family_id",
            "family_id",
        ),
    )

    customer_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "customers.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    family_id: Mapped[UUID] = mapped_column(
        Uuid,
        nullable=False,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    replaced_by_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "customer_sessions.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
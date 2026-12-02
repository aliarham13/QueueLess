
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Uuid,
    event,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    __table_args__ = (
        CheckConstraint(
            "actor_type IN ('user', 'customer', 'system')",
            name="audit_logs_actor_type_valid",
        ),
        CheckConstraint(
            "length(trim(action)) > 0",
            name="audit_logs_action_not_empty",
        ),
        CheckConstraint(
            "length(trim(entity_type)) > 0",
            name="audit_logs_entity_type_not_empty",
        ),
        Index(
            "ix_audit_logs_business_created_at",
            "business_id",
            "created_at",
        ),
        Index(
            "ix_audit_logs_business_action_created_at",
            "business_id",
            "action",
            "created_at",
        ),
        Index(
            "ix_audit_logs_business_entity_created_at",
            "business_id",
            "entity_type",
            "entity_id",
            "created_at",
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "businesses.id",
            ondelete="RESTRICT",
            name="audit_logs_business_id_fkey",
        ),
        nullable=False,
        index=True,
    )

    # ORM relationship ensures SQLAlchemy inserts a new Business
    # before inserting its corresponding AuditLog.
    business = relationship("Business")

    actor_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    # No foreign key: historical audit records should not depend
    # on the continued existence of the actor.
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    entity_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
    )


@event.listens_for(AuditLog, "before_update")
def prevent_audit_log_update(mapper, connection, target):
    raise ValueError("Audit log records are immutable.")


@event.listens_for(AuditLog, "before_delete")
def prevent_audit_log_delete(mapper, connection, target):
    raise ValueError("Audit log records cannot be deleted.")

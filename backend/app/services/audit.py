
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import event, func, inspect, select
from sqlalchemy.orm import Session

from app.db.models.audit import AuditLog
from app.db.models.business import Business
from app.db.models.queue import (
    QueueSchedule,
    QueueTemplate,
    QueueSession,
    SessionQueue,
)
from app.db.models.token import Token


TRACKED_MODELS = {
    Business: "business",
    QueueSchedule: "queue_schedule",
    QueueTemplate: "queue_template",
    QueueSession: "queue_session",
    SessionQueue: "session_queue",
    Token: "token",
}


def _get_changed_fields(record) -> list[str]:
    state = inspect(record)

    return sorted(
        attribute.key
        for attribute in state.mapper.column_attrs
        if attribute.key not in {
            "id",
            "created_at",
            "updated_at",
        }
        and state.attrs[attribute.key].history.has_changes()
    )


def _get_audit_action(
    record,
    entity_type: str,
    is_new: bool,
    changed_fields: list[str],
) -> str:

    if is_new:
        if entity_type == "queue_session":
            return "queue_session.generated"

        return f"{entity_type}.created"

    if (
        "revoked_at" in changed_fields
        and getattr(record, "revoked_at", None) is not None
    ):
        return f"{entity_type}.revoked"

    if "is_active" in changed_fields:
        if record.is_active:
            return f"{entity_type}.activated"

        return f"{entity_type}.deactivated"

    if "status" in changed_fields:
        return f"{entity_type}.{record.status}"

    return f"{entity_type}.updated"


def audit_before_flush(
    session: Session,
    flush_context,
    instances,
) -> None:
    """
    Create audit records for tracked ORM changes.

    Audit rows are added to the same session and transaction as the
    original changes. A rollback therefore removes both.
    """

    new_records = [
        record
        for record in session.new
        if type(record) in TRACKED_MODELS
    ]

    dirty_records = [
        record
        for record in session.dirty
        if (
            type(record) in TRACKED_MODELS
            and record not in session.new
            and session.is_modified(
                record,
                include_collections=False,
            )
        )
    ]

    for record in new_records + dirty_records:
        entity_type = TRACKED_MODELS[type(record)]
        is_new = record in new_records

        changed_fields = _get_changed_fields(record)

        if not is_new and not changed_fields:
            continue

        # Assign the ID before INSERT so the audit record can
        # reference the same entity ID in this flush.
        if record.id is None:
            record.id = uuid4()

        if isinstance(record, Business):
            business_id = record.id
        else:
            business_id = record.business_id

        if business_id is None:
            continue

        action = _get_audit_action(
            record=record,
            entity_type=entity_type,
            is_new=is_new,
            changed_fields=changed_fields,
        )

        details = {
            "changed_fields": changed_fields,
        }

        # Avoid storing personal information in audit details.
        if "status" in changed_fields:
            details["status"] = record.status

        if "is_active" in changed_fields:
            details["is_active"] = record.is_active

        if (
            "revoked_at" in changed_fields
            and record.revoked_at is not None
        ):
            details["revoked"] = True

        if is_new and isinstance(record, Token):
            details["token_number"] = record.token_number

        if (
            is_new
            and isinstance(record, QueueSession)
            and record.session_date is not None
        ):
            details["session_date"] = record.session_date.isoformat()

        audit_log = AuditLog(
            actor_type=session.info.get(
                "audit_actor_type",
                "system",
            ),
            actor_id=session.info.get("audit_actor_id"),
            action=action,
            entity_type=entity_type,
            entity_id=record.id,
            details=details,
        )

        if isinstance(record, Business):
            # Establish the ORM dependency so SQLAlchemy inserts
            # the Business before its AuditLog.
            audit_log.business = record
        else:
            audit_log.business_id = business_id

        session.add(audit_log)


def get_audit_logs(
    db: Session,
    business_id: UUID,
    limit: int = 20,
    offset: int = 0,
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> dict:

    filters = [
        AuditLog.business_id == business_id,
    ]

    if action is not None:
        filters.append(AuditLog.action == action)

    if entity_type is not None:
        filters.append(AuditLog.entity_type == entity_type)

    if entity_id is not None:
        filters.append(AuditLog.entity_id == entity_id)

    if start_date is not None:
        filters.append(AuditLog.created_at >= start_date)

    if end_date is not None:
        filters.append(AuditLog.created_at <= end_date)

    total = db.scalar(
        select(func.count(AuditLog.id)).where(*filters)
    ) or 0

    items = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(
            AuditLog.created_at.desc(),
            AuditLog.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# Register the audit listener exactly once.
if not event.contains(
    Session,
    "before_flush",
    audit_before_flush,
):
    event.listen(
        Session,
        "before_flush",
        audit_before_flush,
    )

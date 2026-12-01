from datetime import date, datetime, time, timedelta, timezone

from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.business import Business
from app.db.models.token import Token
from app.db.models.queue import (
    QueueSchedule,
    QueueTemplate,
    QueueSession,
    SessionQueue,
)
from app.services.realtime import publish_queue_event

class QueueNotFoundError(Exception):
    pass


class QueueConflictError(Exception):
    pass


class InvalidQueueDataError(ValueError):
    pass


class QueueStateError(Exception):
    pass


TERMINAL_STATUSES = {
    "completed",
    "ended",
    "cancelled",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_schedule(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
) -> QueueSchedule:

    schedule = db.scalar(
        select(QueueSchedule).where(
            QueueSchedule.id == schedule_id,
            QueueSchedule.business_id == business_id,
        )
    )

    if schedule is None:
        raise QueueNotFoundError("Queue schedule not found.")

    return schedule


def _get_template(
    db: Session,
    business_id: UUID,
    template_id: UUID,
) -> QueueTemplate:

    template = db.scalar(
        select(QueueTemplate).where(
            QueueTemplate.id == template_id,
            QueueTemplate.business_id == business_id,
        )
    )

    if template is None:
        raise QueueNotFoundError("Queue template not found.")

    return template


def _get_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    queue_session = db.scalar(
        select(QueueSession).where(
            QueueSession.id == session_id,
            QueueSession.business_id == business_id,
        )
    )

    if queue_session is None:
        raise QueueNotFoundError("Queue session not found.")

    return queue_session


def _get_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    session_queue = db.scalar(
        select(SessionQueue).where(
            SessionQueue.id == session_queue_id,
            SessionQueue.business_id == business_id,
        )
    )

    if session_queue is None:
        raise QueueNotFoundError("Session queue not found.")

    return session_queue


def _commit_and_refresh(
    db: Session,
    record,
):
    try:
        if isinstance(record, SessionQueue):
            publish_queue_event(
                db=db,
                event="queue.updated",
                business_id=record.business_id,
                session_queue_id=record.id,
                template_id=record.queue_template_id,
            )

        elif isinstance(record, QueueSession):
            session_queues = db.execute(
                select(
                    SessionQueue.id,
                    SessionQueue.queue_template_id,
                ).where(
                    SessionQueue.session_id == record.id,
                    SessionQueue.business_id == record.business_id,
                )
            ).all()

            for session_queue_id, template_id in session_queues:
                publish_queue_event(
                    db=db,
                    event="queue.session_updated",
                    business_id=record.business_id,
                    session_queue_id=session_queue_id,
                    template_id=template_id,
                )

        elif isinstance(record, QueueTemplate):
            publish_queue_event(
                db=db,
                event="queue.updated",
                business_id=record.business_id,
                session_queue_id=None,
                template_id=record.id,
            )

        elif isinstance(record, QueueSchedule):
            templates = db.execute(
                select(QueueTemplate.id).where(
                    QueueTemplate.schedule_id == record.id,
                    QueueTemplate.business_id == record.business_id,
                )
            ).all()

            for (template_id,) in templates:
                publish_queue_event(
                    db=db,
                    event="queue.updated",
                    business_id=record.business_id,
                    session_queue_id=None,
                    template_id=template_id,
                )

        db.commit()
        db.refresh(record)

        return record

    except Exception:
        db.rollback()
        raise
    
def _validate_timezone(timezone_name: str) -> ZoneInfo:

    if not isinstance(timezone_name, str) or not timezone_name.strip():
        raise InvalidQueueDataError(
            "A valid timezone is required."
        )

    try:
        return ZoneInfo(timezone_name.strip())

    except (ZoneInfoNotFoundError, ValueError) as error:
        raise InvalidQueueDataError(
            "The supplied timezone is not a valid IANA timezone."
        ) from error


def _validate_schedule_configuration(
    schedule_type: str,
    configuration: dict,
) -> None:

    _validate_timezone(configuration.get("timezone"))

    if schedule_type == "recurring":

        required_fields = (
            "effective_from",
            "days_of_week",
            "start_time",
            "end_time",
        )

        for field in required_fields:
            if configuration.get(field) is None:
                raise InvalidQueueDataError(
                    f"{field.replace('_', ' ').capitalize()} is required for recurring schedules."
                )

        effective_from = configuration["effective_from"]
        effective_until = configuration.get("effective_until")
        days_of_week = configuration["days_of_week"]
        start_time = configuration["start_time"]
        end_time = configuration["end_time"]

        if (
            effective_until is not None
            and effective_until < effective_from
        ):
            raise InvalidQueueDataError(
                "The schedule end date cannot be before its start date."
            )

        if not isinstance(days_of_week, list) or not days_of_week:
            raise InvalidQueueDataError(
                "Select at least one day for a recurring schedule."
            )

        if len(days_of_week) > 7:
            raise InvalidQueueDataError(
                "A recurring schedule cannot contain more than seven days."
            )

        if any(
            type(day) is not int or day < 0 or day > 6
            for day in days_of_week
        ):
            raise InvalidQueueDataError(
                "Days of week must use values from 0 to 6."
            )

        if len(set(days_of_week)) != len(days_of_week):
            raise InvalidQueueDataError(
                "Days of week cannot contain duplicates."
            )

        if (
            not isinstance(start_time, time)
            or not isinstance(end_time, time)
            or start_time.tzinfo is not None
            or end_time.tzinfo is not None
        ):
            raise InvalidQueueDataError(
                "Recurring schedule times must be local times without timezone information."
            )

        if end_time <= start_time:
            raise InvalidQueueDataError(
                "The schedule end time must be later than its start time. Overnight schedules are not supported."
            )

        if (
            configuration.get("one_time_starts_at") is not None
            or configuration.get("one_time_ends_at") is not None
        ):
            raise InvalidQueueDataError(
                "One-time date fields cannot be used with a recurring schedule."
            )

    elif schedule_type == "one_time":

        starts_at = configuration.get("one_time_starts_at")
        ends_at = configuration.get("one_time_ends_at")

        if starts_at is None or ends_at is None:
            raise InvalidQueueDataError(
                "Start and end date-times are required for a one-time schedule."
            )

        if (
            starts_at.tzinfo is None
            or starts_at.utcoffset() is None
            or ends_at.tzinfo is None
            or ends_at.utcoffset() is None
        ):
            raise InvalidQueueDataError(
                "One-time schedule date-times must include timezone information."
            )

        if ends_at <= starts_at:
            raise InvalidQueueDataError(
                "The one-time schedule end must be later than its start."
            )

        recurring_fields = (
            "effective_from",
            "effective_until",
            "days_of_week",
            "start_time",
            "end_time",
        )

        if any(
            configuration.get(field) is not None
            for field in recurring_fields
        ):
            raise InvalidQueueDataError(
                "Recurring schedule fields cannot be used with a one-time schedule."
            )

    else:
        raise InvalidQueueDataError(
            "Schedule type must be recurring or one_time."
        )


def create_queue_schedule(
    db: Session,
    business_id: UUID,
    schedule_data: dict,
) -> QueueSchedule:

    name = schedule_data.get("name")

    if not isinstance(name, str) or not name.strip():
        raise InvalidQueueDataError(
            "Schedule name cannot be empty."
        )

    schedule_type = schedule_data.get("schedule_type")

    configuration = {
        "timezone": schedule_data.get("timezone"),
        "effective_from": schedule_data.get("effective_from"),
        "effective_until": schedule_data.get("effective_until"),
        "days_of_week": schedule_data.get("days_of_week"),
        "start_time": schedule_data.get("start_time"),
        "end_time": schedule_data.get("end_time"),
        "one_time_starts_at": schedule_data.get(
            "one_time_starts_at"
        ),
        "one_time_ends_at": schedule_data.get(
            "one_time_ends_at"
        ),
    }

    _validate_schedule_configuration(
        schedule_type,
        configuration,
    )

    schedule = QueueSchedule(
        business_id=business_id,
        name=name.strip(),
        schedule_type=schedule_type,
        timezone=schedule_data["timezone"].strip(),
        effective_from=configuration["effective_from"],
        effective_until=configuration["effective_until"],
        days_of_week=configuration["days_of_week"],
        start_time=configuration["start_time"],
        end_time=configuration["end_time"],
        one_time_starts_at=configuration["one_time_starts_at"],
        one_time_ends_at=configuration["one_time_ends_at"],
        is_active=True,
    )

    db.add(schedule)

    return _commit_and_refresh(db, schedule)


def get_queue_schedule(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
) -> QueueSchedule:

    return _get_schedule(
        db,
        business_id,
        schedule_id,
    )


def list_queue_schedules(
    db: Session,
    business_id: UUID,
) -> list[QueueSchedule]:

    return db.scalars(
        select(QueueSchedule)
        .where(
            QueueSchedule.business_id == business_id
        )
        .order_by(QueueSchedule.created_at.desc())
    ).all()


def update_queue_schedule(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
    schedule_data: dict,
) -> QueueSchedule:

    if not schedule_data:
        raise InvalidQueueDataError(
            "At least one schedule field must be provided."
        )

    schedule = _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    if schedule.revoked_at is not None:
        raise QueueStateError(
            "A revoked schedule cannot be updated."
        )

    allowed_fields = {
        "name",
        "timezone",
        "effective_from",
        "effective_until",
        "days_of_week",
        "start_time",
        "end_time",
        "one_time_starts_at",
        "one_time_ends_at",
    }

    if not set(schedule_data).issubset(allowed_fields):
        raise InvalidQueueDataError(
            "One or more supplied schedule fields cannot be updated."
        )

    candidate = {
        "timezone": schedule.timezone,
        "effective_from": schedule.effective_from,
        "effective_until": schedule.effective_until,
        "days_of_week": schedule.days_of_week,
        "start_time": schedule.start_time,
        "end_time": schedule.end_time,
        "one_time_starts_at": schedule.one_time_starts_at,
        "one_time_ends_at": schedule.one_time_ends_at,
    }

    candidate.update({
        key: value
        for key, value in schedule_data.items()
        if key != "name"
    })

    if "name" in schedule_data:
        name = schedule_data["name"]

        if not isinstance(name, str) or not name.strip():
            raise InvalidQueueDataError(
                "Schedule name cannot be empty."
            )

        schedule.name = name.strip()

    _validate_schedule_configuration(
        schedule.schedule_type,
        candidate,
    )

    for field, value in candidate.items():
        setattr(schedule, field, value)

    return _commit_and_refresh(db, schedule)


def deactivate_queue_schedule(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
) -> QueueSchedule:

    schedule = _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    if schedule.revoked_at is not None:
        raise QueueStateError(
            "A revoked schedule cannot be activated or deactivated."
        )

    schedule.is_active = False

    return _commit_and_refresh(db, schedule)


def activate_queue_schedule(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
) -> QueueSchedule:

    schedule = _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    if schedule.revoked_at is not None:
        raise QueueStateError(
            "A revoked schedule cannot be reactivated."
        )

    schedule.is_active = True

    return _commit_and_refresh(db, schedule)


def revoke_queue_schedule(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
) -> QueueSchedule:

    schedule = _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    if schedule.revoked_at is not None:
        raise QueueStateError(
            "This schedule has already been revoked."
        )

    schedule.is_active = False
    schedule.revoked_at = _now()

    return _commit_and_refresh(db, schedule)


def create_queue_template(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
    template_data: dict,
) -> QueueTemplate:

    schedule = _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    if not schedule.is_active or schedule.revoked_at is not None:
        raise QueueStateError(
            "Queues cannot be added to an inactive or revoked schedule."
        )

    name = template_data.get("name")

    if not isinstance(name, str) or not name.strip():
        raise InvalidQueueDataError(
            "Queue name cannot be empty."
        )

    description = template_data.get("description")

    if isinstance(description, str):
        description = description.strip() or None

    template = QueueTemplate(
        business_id=business_id,
        schedule_id=schedule_id,
        name=name.strip(),
        description=description,
        is_active=True,
    )

    db.add(template)

    return _commit_and_refresh(db, template)


def get_queue_template(
    db: Session,
    business_id: UUID,
    template_id: UUID,
) -> QueueTemplate:

    return _get_template(
        db,
        business_id,
        template_id,
    )


def list_queue_templates(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
) -> list[QueueTemplate]:

    _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    return db.scalars(
        select(QueueTemplate)
        .where(
            QueueTemplate.business_id == business_id,
            QueueTemplate.schedule_id == schedule_id,
        )
        .order_by(QueueTemplate.created_at.asc())
    ).all()


def update_queue_template(
    db: Session,
    business_id: UUID,
    template_id: UUID,
    template_data: dict,
) -> QueueTemplate:

    if not template_data:
        raise InvalidQueueDataError(
            "At least one queue field must be provided."
        )

    template = _get_template(
        db,
        business_id,
        template_id,
    )

    if template.revoked_at is not None:
        raise QueueStateError(
            "A revoked queue cannot be updated."
        )

    allowed_fields = {"name", "description"}

    if not set(template_data).issubset(allowed_fields):
        raise InvalidQueueDataError(
            "One or more supplied queue fields cannot be updated."
        )

    if "name" in template_data:
        name = template_data["name"]

        if not isinstance(name, str) or not name.strip():
            raise InvalidQueueDataError(
                "Queue name cannot be empty."
            )

        template.name = name.strip()

    if "description" in template_data:
        description = template_data["description"]

        if isinstance(description, str):
            description = description.strip() or None

        template.description = description

    return _commit_and_refresh(db, template)


def deactivate_queue_template(
    db: Session,
    business_id: UUID,
    template_id: UUID,
) -> QueueTemplate:

    template = _get_template(
        db,
        business_id,
        template_id,
    )

    if template.revoked_at is not None:
        raise QueueStateError(
            "A revoked queue cannot be activated or deactivated."
        )

    template.is_active = False
    template.deactivated_at = _now()

    return _commit_and_refresh(db, template)


def activate_queue_template(
    db: Session,
    business_id: UUID,
    template_id: UUID,
) -> QueueTemplate:

    template = _get_template(
        db,
        business_id,
        template_id,
    )

    if template.revoked_at is not None:
        raise QueueStateError(
            "A revoked queue cannot be reactivated."
        )

    template.is_active = True
    template.deactivated_at = None

    return _commit_and_refresh(db, template)


def revoke_queue_template(
    db: Session,
    business_id: UUID,
    template_id: UUID,
) -> QueueTemplate:

    template = _get_template(
        db,
        business_id,
        template_id,
    )

    if template.revoked_at is not None:
        raise QueueStateError(
            "This queue has already been revoked."
        )

    template.is_active = False
    template.revoked_at = _now()

    return _commit_and_refresh(db, template)


def _get_session_window(
    schedule: QueueSchedule,
    session_date: date,
) -> tuple[datetime, datetime] | None:

    if schedule.schedule_type == "recurring":

        if session_date < schedule.effective_from:
            return None

        if (
            schedule.effective_until is not None
            and session_date > schedule.effective_until
        ):
            return None

        if session_date.weekday() not in schedule.days_of_week:
            return None

        local_timezone = _validate_timezone(schedule.timezone)

        starts_at = datetime.combine(
            session_date,
            schedule.start_time,
            tzinfo=local_timezone,
        )

        ends_at = datetime.combine(
            session_date,
            schedule.end_time,
            tzinfo=local_timezone,
        )

        return starts_at, ends_at

    if schedule.schedule_type == "one_time":

        local_timezone = _validate_timezone(schedule.timezone)

        local_start_date = (
            schedule.one_time_starts_at
            .astimezone(local_timezone)
            .date()
        )

        if session_date != local_start_date:
            return None

        return (
            schedule.one_time_starts_at,
            schedule.one_time_ends_at,
        )

    return None


def generate_queue_session(
    db: Session,
    business_id: UUID,
    schedule_id: UUID,
    session_date: date,
) -> QueueSession | None:

    schedule = _get_schedule(
        db,
        business_id,
        schedule_id,
    )

    if not schedule.is_active or schedule.revoked_at is not None:
        return None

    existing_session = db.scalar(
        select(QueueSession).where(
            QueueSession.business_id == business_id,
            QueueSession.schedule_id == schedule_id,
            QueueSession.session_date == session_date,
        )
    )

    if existing_session is not None:
        return existing_session

    session_window = _get_session_window(
        schedule,
        session_date,
    )

    if session_window is None:
        return None

    starts_at, ends_at = session_window

    templates = db.scalars(
        select(QueueTemplate).where(
            QueueTemplate.business_id == business_id,
            QueueTemplate.schedule_id == schedule_id,
            QueueTemplate.is_active.is_(True),
            QueueTemplate.revoked_at.is_(None),
        )
    ).all()

    if not templates:
        return None

    queue_session = QueueSession(
        business_id=business_id,
        schedule_id=schedule_id,
        session_date=session_date,
        starts_at=starts_at,
        ends_at=ends_at,
        status="scheduled",
    )

    try:
        db.add(queue_session)
        db.flush()

        for template in templates:
            db.add(
                SessionQueue(
                    business_id=business_id,
                    session_id=queue_session.id,
                    queue_template_id=template.id,
                    name=template.name,
                    description=template.description,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    status="scheduled",
                )
            )

        db.flush()

        session_queues = db.execute(
            select(
                SessionQueue.id,
                SessionQueue.queue_template_id,
            ).where(
                SessionQueue.session_id == queue_session.id,
                SessionQueue.business_id == business_id,
            )
        ).all()

        for session_queue_id, template_id in session_queues:
            publish_queue_event(
                db=db,
                event="queue.updated",
                business_id=business_id,
                session_queue_id=session_queue_id,
                template_id=template_id,
            )

        db.commit()
        db.refresh(queue_session)

        return queue_session

    except IntegrityError:
        db.rollback()

        existing_session = db.scalar(
            select(QueueSession).where(
                QueueSession.business_id == business_id,
                QueueSession.schedule_id == schedule_id,
                QueueSession.session_date == session_date,
            )
        )

        if existing_session is not None:
            return existing_session

        raise

    except Exception:
        db.rollback()
        raise


def get_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    return _get_session(
        db,
        business_id,
        session_id,
    )


def list_queue_sessions(
    db: Session,
    business_id: UUID,
    schedule_id: UUID | None = None,
) -> list[QueueSession]:

    query = select(QueueSession).where(
        QueueSession.business_id == business_id
    )

    if schedule_id is not None:
        query = query.where(
            QueueSession.schedule_id == schedule_id
        )

    return db.scalars(
        query.order_by(
            QueueSession.session_date.desc()
        )
    ).all()


def update_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
    session_data: dict,
) -> QueueSession:

    if not session_data:
        raise InvalidQueueDataError(
            "At least one session field must be provided."
        )

    if not set(session_data).issubset({"starts_at", "ends_at"}):
        raise InvalidQueueDataError(
            "One or more supplied session fields cannot be updated."
        )

    queue_session = _get_session(
        db,
        business_id,
        session_id,
    )

    if queue_session.status in TERMINAL_STATUSES:
        raise QueueStateError(
            "A completed, ended, or cancelled session is read-only."
        )

    starts_at = session_data.get(
        "starts_at",
        queue_session.starts_at,
    )

    ends_at = session_data.get(
        "ends_at",
        queue_session.ends_at,
    )

    _validate_datetime_interval(
        starts_at,
        ends_at,
    )

    for field, value in session_data.items():
        setattr(queue_session, field, value)

    return _commit_and_refresh(db, queue_session)


def get_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    return _get_session_queue(
        db,
        business_id,
        session_queue_id,
    )


def list_session_queues(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> list[SessionQueue]:

    _get_session(
        db,
        business_id,
        session_id,
    )

    return db.scalars(
        select(SessionQueue)
        .where(
            SessionQueue.business_id == business_id,
            SessionQueue.session_id == session_id,
        )
        .order_by(SessionQueue.created_at.asc())
    ).all()


def update_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    queue_data: dict,
) -> SessionQueue:

    if not queue_data:
        raise InvalidQueueDataError(
            "At least one session queue field must be provided."
        )

    allowed_fields = {
        "name",
        "description",
        "starts_at",
        "ends_at",
    }

    if not set(queue_data).issubset(allowed_fields):
        raise InvalidQueueDataError(
            "One or more supplied session queue fields cannot be updated."
        )

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
    )

    if session_queue.status in TERMINAL_STATUSES:
        raise QueueStateError(
            "A completed, ended, or cancelled queue is read-only."
        )

    candidate_name = queue_data.get(
        "name",
        session_queue.name,
    )

    if not isinstance(candidate_name, str) or not candidate_name.strip():
        raise InvalidQueueDataError(
            "Queue name cannot be empty."
        )

    starts_at = queue_data.get(
        "starts_at",
        session_queue.starts_at,
    )

    ends_at = queue_data.get(
        "ends_at",
        session_queue.ends_at,
    )

    _validate_datetime_interval(
        starts_at,
        ends_at,
    )

    for field, value in queue_data.items():
        if field == "name":
            value = value.strip()

        elif field == "description" and isinstance(value, str):
            value = value.strip() or None

        setattr(session_queue, field, value)

    return _commit_and_refresh(db, session_queue)


def _validate_datetime_interval(
    starts_at: datetime,
    ends_at: datetime,
) -> None:

    if (
        not isinstance(starts_at, datetime)
        or not isinstance(ends_at, datetime)
        or starts_at.tzinfo is None
        or starts_at.utcoffset() is None
        or ends_at.tzinfo is None
        or ends_at.utcoffset() is None
    ):
        raise InvalidQueueDataError(
            "Start and end date-times must include timezone information."
        )

    if ends_at <= starts_at:
        raise InvalidQueueDataError(
            "The end date-time must be later than the start date-time."
        )


def _transition_status(
    db: Session,
    record,
    allowed_statuses: set[str],
    new_status: str,
    timestamp_field: str | None = None,
) -> object:

    if record.status not in allowed_statuses:
        raise QueueStateError(
            f"Cannot change status from {record.status} to {new_status}."
        )

    record.status = new_status

    if timestamp_field is not None:
        setattr(record, timestamp_field, _now())

    return _commit_and_refresh(db, record)


def start_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    return _transition_status(
        db,
        _get_session(db, business_id, session_id),
        {"scheduled"},
        "active",
        "started_at",
    )


def pause_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    return _transition_status(
        db,
        _get_session(db, business_id, session_id),
        {"active"},
        "paused",
    )


def resume_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    return _transition_status(
        db,
        _get_session(db, business_id, session_id),
        {"paused"},
        "active",
    )


def complete_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    return _transition_status(
        db,
        _get_session(db, business_id, session_id),
        {"active"},
        "completed",
        "completed_at",
    )


def end_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
    reason: str,
) -> QueueSession:

    if not isinstance(reason, str) or not reason.strip():
        raise InvalidQueueDataError(
            "An explanation is required when ending a session."
        )

    queue_session = _get_session(
        db,
        business_id,
        session_id,
    )

    if queue_session.status in TERMINAL_STATUSES:
        raise QueueStateError(
            "This session is already closed."
        )

    queue_session.status = "ended"
    queue_session.ended_at = _now()
    queue_session.ended_reason = reason.strip()

    return _commit_and_refresh(db, queue_session)


def cancel_queue_session(
    db: Session,
    business_id: UUID,
    session_id: UUID,
) -> QueueSession:

    return _transition_status(
        db,
        _get_session(db, business_id, session_id),
        {"scheduled"},
        "cancelled",
    )


def start_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    return _transition_status(
        db,
        _get_session_queue(db, business_id, session_queue_id),
        {"scheduled"},
        "active",
        "started_at",
    )


def pause_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    return _transition_status(
        db,
        _get_session_queue(db, business_id, session_queue_id),
        {"active"},
        "paused",
    )


def resume_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    return _transition_status(
        db,
        _get_session_queue(db, business_id, session_queue_id),
        {"paused"},
        "active",
    )


def complete_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    return _transition_status(
        db,
        _get_session_queue(db, business_id, session_queue_id),
        {"active"},
        "completed",
        "completed_at",
    )


def end_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    reason: str,
) -> SessionQueue:

    if not isinstance(reason, str) or not reason.strip():
        raise InvalidQueueDataError(
            "An explanation is required when ending a queue."
        )

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
    )

    if session_queue.status in TERMINAL_STATUSES:
        raise QueueStateError(
            "This queue is already closed."
        )

    session_queue.status = "ended"
    session_queue.ended_at = _now()
    session_queue.ended_reason = reason.strip()

    return _commit_and_refresh(db, session_queue)


def cancel_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> SessionQueue:

    return _transition_status(
        db,
        _get_session_queue(db, business_id, session_queue_id),
        {"scheduled"},
        "cancelled",
    )


def _get_next_public_session_window(
    schedule: QueueSchedule,
    current_time: datetime,
    after_date: date,
) -> tuple[date, datetime, datetime] | None:

    local_timezone = _validate_timezone(schedule.timezone)

    if schedule.schedule_type == "one_time":
        session_date = schedule.one_time_starts_at.astimezone(
            local_timezone
        ).date()

        if session_date < after_date:
            return None

        session_window = _get_session_window(
            schedule,
            session_date,
        )

        if session_window is None:
            return None

        starts_at, ends_at = session_window

        if ends_at <= current_time:
            return None

        return session_date, starts_at, ends_at

    if schedule.schedule_type == "recurring":
        candidate_date = max(
            after_date,
            schedule.effective_from,
        )

        for day_offset in range(8):
            session_date = candidate_date + timedelta(
                days=day_offset
            )

            if (
                schedule.effective_until is not None
                and session_date > schedule.effective_until
            ):
                break

            session_window = _get_session_window(
                schedule,
                session_date,
            )

            if session_window is None:
                continue

            starts_at, ends_at = session_window

            if ends_at <= current_time:
                continue

            return session_date, starts_at, ends_at

    return None


def get_public_queue(
    db: Session,
    template_id: UUID,
) -> dict:

    template = db.scalar(
        select(QueueTemplate).where(
            QueueTemplate.id == template_id,
        )
    )

    if (
        template is None
        or not template.is_active
        or template.revoked_at is not None
    ):
        raise QueueNotFoundError("Public queue not found.")

    business = db.scalar(
        select(Business).where(
            Business.id == template.business_id,
            Business.is_active.is_(True),
        )
    )

    if business is None:
        raise QueueNotFoundError("Public queue not found.")

    schedule = db.scalar(
        select(QueueSchedule).where(
            QueueSchedule.id == template.schedule_id,
            QueueSchedule.business_id == business.id,
            QueueSchedule.is_active.is_(True),
            QueueSchedule.revoked_at.is_(None),
        )
    )

    if schedule is None:
        raise QueueNotFoundError("Public queue not found.")

    current_time = _now()
    local_timezone = _validate_timezone(schedule.timezone)

    after_date = current_time.astimezone(
        local_timezone
    ).date()

    for _ in range(8):
        next_session = _get_next_public_session_window(
            schedule=schedule,
            current_time=current_time,
            after_date=after_date,
        )

        if next_session is None:
            break

        session_date, starts_at, ends_at = next_session

        queue_session = db.scalar(
            select(QueueSession).where(
                QueueSession.business_id == business.id,
                QueueSession.schedule_id == schedule.id,
                QueueSession.session_date == session_date,
            )
        )

        if queue_session is None:
            return {
                "business_name": business.name,
                "queue_name": template.name,
                "description": template.description,
                "status": "scheduled",
                "session_date": session_date,
                "starts_at": starts_at,
                "ends_at": ends_at,
                "currently_serving_token": None,
                "waiting_count": 0,
                "is_accepting_customers": False,
            }

        if (
            queue_session.status in TERMINAL_STATUSES
            or queue_session.ends_at <= current_time
        ):
            after_date = session_date + timedelta(days=1)
            continue

        session_queue = db.scalar(
            select(SessionQueue).where(
                SessionQueue.business_id == business.id,
                SessionQueue.session_id == queue_session.id,
                SessionQueue.queue_template_id == template.id,
            )
        )

        if session_queue is None:
            after_date = session_date + timedelta(days=1)
            continue

        if (
            session_queue.status in TERMINAL_STATUSES
            or session_queue.ends_at <= current_time
        ):
            after_date = session_date + timedelta(days=1)
            continue

        status = "scheduled"

        if (
            queue_session.status == "paused"
            or session_queue.status == "paused"
        ):
            status = "paused"

        elif (
            queue_session.status == "active"
            and session_queue.status == "active"
        ):
            status = "active"

        waiting_count = db.scalar(
            select(func.count(Token.id)).where(
                Token.business_id == business.id,
                Token.session_queue_id == session_queue.id,
                Token.status == "waiting",
            )
        ) or 0

        currently_serving_token = db.scalar(
            select(Token.token_number).where(
                Token.business_id == business.id,
                Token.session_queue_id == session_queue.id,
                Token.status == "serving",
            )
        )

        return {
            "business_name": business.name,
            "queue_name": session_queue.name,
            "description": session_queue.description,
            "status": status,
            "session_date": queue_session.session_date,
            "starts_at": session_queue.starts_at,
            "ends_at": session_queue.ends_at,
            "currently_serving_token": currently_serving_token,
            "waiting_count": waiting_count,
            "is_accepting_customers": status == "active",
        }

    return {
        "business_name": business.name,
        "queue_name": template.name,
        "description": template.description,
        "status": "unavailable",
        "session_date": None,
        "starts_at": None,
        "ends_at": None,
        "currently_serving_token": None,
        "waiting_count": 0,
        "is_accepting_customers": False,
    }

def generate_upcoming_queue_sessions(
    db: Session,
    now: datetime | None = None,
    horizon_days: int = 7,
) -> int:
    if type(horizon_days) is not int or horizon_days < 1:
        raise ValueError(
            "The generation horizon must be a positive integer."
        )

    now = now or _now()

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError(
            "The current datetime must include timezone information."
        )

    schedules = db.scalars(
        select(QueueSchedule).where(
            QueueSchedule.is_active.is_(True),
            QueueSchedule.revoked_at.is_(None),
        )
    ).all()

    processed_sessions = 0

    for schedule in schedules:
        local_timezone = _validate_timezone(schedule.timezone)

        local_today = now.astimezone(local_timezone).date()
        last_date = local_today + timedelta(days=horizon_days - 1)

        if schedule.schedule_type == "recurring":
            start_date = max(
                local_today,
                schedule.effective_from,
            )

            end_date = last_date

            if schedule.effective_until is not None:
                end_date = min(
                    end_date,
                    schedule.effective_until,
                )

            if start_date > end_date:
                continue

            session_dates = (
                start_date + timedelta(days=offset)
                for offset in range(
                    (end_date - start_date).days + 1
                )
            )

        elif schedule.schedule_type == "one_time":
            session_date = (
                schedule.one_time_starts_at
                .astimezone(local_timezone)
                .date()
            )

            if not local_today <= session_date <= last_date:
                continue

            session_dates = [session_date]

        else:
            continue

        for session_date in session_dates:
            session_window = _get_session_window(
                schedule,
                session_date,
            )

            if session_window is None:
                continue

            _, ends_at = session_window

            if ends_at <= now:
                continue

            queue_session = generate_queue_session(
                db=db,
                business_id=schedule.business_id,
                schedule_id=schedule.id,
                session_date=session_date,
            )

            if queue_session is not None:
                processed_sessions += 1

    return processed_sessions
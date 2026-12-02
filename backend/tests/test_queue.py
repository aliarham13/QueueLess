
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete, select

from app.db.models.business import Business
from app.db.models.audit import AuditLog
from app.db.models.queue import (
    QueueSchedule,
    QueueTemplate,
    QueueSession,
    SessionQueue,
)
from app.db.models.user import User
from fastapi.testclient import TestClient

from app.db.database import get_db
from app.services.password import hash_password
from main import app
from settings import settings
from app.services.queue import (
    InvalidQueueDataError,
    QueueNotFoundError,
    QueueStateError,
    activate_queue_template,
    cancel_queue_session,
    complete_queue_session,
    complete_session_queue,
    create_queue_schedule,
    create_queue_template,
    deactivate_queue_template,
    end_queue_session,
    end_session_queue,
    generate_queue_session,
    get_queue_schedule,
    get_queue_session,
    get_queue_template,
    list_queue_schedules,
    list_queue_sessions,
    list_queue_templates,
    list_session_queues,
    pause_queue_session,
    pause_session_queue,
    resume_queue_session,
    resume_session_queue,
    revoke_queue_template,
    start_queue_session,
    start_session_queue,
    update_queue_schedule,
    update_queue_session,
    update_queue_template,
    update_session_queue,
    generate_upcoming_queue_sessions,
)


def create_test_business(db):
    user = User(
        full_name="Queue Test User",
        email=f"{uuid4()}@example.com",
        password_hash="test-password-hash",
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    business = Business(
        owner_id=user.id,
        name="Queue Test Business",
        category="Retail",
        is_active=True,
    )

    db.add(business)
    db.flush()

    return user, business


def create_recurring_schedule(
    db,
    business_id,
    target_date=None,
):
    target_date = target_date or date.today()

    return create_queue_schedule(
        db=db,
        business_id=business_id,
        schedule_data={
            "name": "Daily Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": target_date,
            "effective_until": None,
            "days_of_week": [target_date.weekday()],
            "start_time": time(9, 0),
            "end_time": time(17, 0),
            "one_time_starts_at": None,
            "one_time_ends_at": None,
        },
    )


def create_test_queue(
    db,
    business_id,
    schedule_id,
    name="General Queue",
):
    return create_queue_template(
        db=db,
        business_id=business_id,
        schedule_id=schedule_id,
        template_data={
            "name": name,
            "description": "General customer queue",
        },
    )


def create_generated_session(
    db,
    business_id,
    schedule_id,
    target_date=None,
):
    target_date = target_date or date.today()

    return generate_queue_session(
        db=db,
        business_id=business_id,
        schedule_id=schedule_id,
        session_date=target_date,
    )


def test_create_recurring_queue_schedule(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    assert schedule.id is not None
    assert schedule.business_id == business.id
    assert schedule.name == "Daily Operations"
    assert schedule.schedule_type == "recurring"
    assert schedule.timezone == "UTC"
    assert schedule.days_of_week == [target_date.weekday()]
    assert schedule.is_active is True
    assert schedule.revoked_at is None


def test_create_queue_schedule_trims_name(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "  Daily Operations  ",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": target_date,
            "days_of_week": [target_date.weekday()],
            "start_time": time(9, 0),
            "end_time": time(17, 0),
        },
    )

    assert schedule.name == "Daily Operations"


def test_create_schedule_rejects_invalid_timezone(db):
    _, business = create_test_business(db)
    target_date = date.today()

    with pytest.raises(InvalidQueueDataError):
        create_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_data={
                "name": "Invalid Timezone Schedule",
                "schedule_type": "recurring",
                "timezone": "Invalid/Timezone",
                "effective_from": target_date,
                "days_of_week": [target_date.weekday()],
                "start_time": time(9, 0),
                "end_time": time(17, 0),
            },
        )


def test_create_schedule_rejects_duplicate_weekdays(db):
    _, business = create_test_business(db)
    target_date = date.today()

    with pytest.raises(InvalidQueueDataError):
        create_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_data={
                "name": "Invalid Schedule",
                "schedule_type": "recurring",
                "timezone": "UTC",
                "effective_from": target_date,
                "days_of_week": [
                    target_date.weekday(),
                    target_date.weekday(),
                ],
                "start_time": time(9, 0),
                "end_time": time(17, 0),
            },
        )


def test_create_schedule_rejects_invalid_weekday(db):
    _, business = create_test_business(db)
    target_date = date.today()

    with pytest.raises(InvalidQueueDataError):
        create_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_data={
                "name": "Invalid Schedule",
                "schedule_type": "recurring",
                "timezone": "UTC",
                "effective_from": target_date,
                "days_of_week": [7],
                "start_time": time(9, 0),
                "end_time": time(17, 0),
            },
        )


def test_create_schedule_rejects_overnight_hours(db):
    _, business = create_test_business(db)
    target_date = date.today()

    with pytest.raises(InvalidQueueDataError):
        create_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_data={
                "name": "Overnight Schedule",
                "schedule_type": "recurring",
                "timezone": "UTC",
                "effective_from": target_date,
                "days_of_week": [target_date.weekday()],
                "start_time": time(22, 0),
                "end_time": time(2, 0),
            },
        )


def test_create_one_time_schedule(db):
    _, business = create_test_business(db)

    starts_at = datetime(
        2027, 1, 15, 10, 0,
        tzinfo=timezone.utc,
    )

    ends_at = datetime(
        2027, 1, 15, 18, 0,
        tzinfo=timezone.utc,
    )

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "Wedding Reception",
            "schedule_type": "one_time",
            "timezone": "UTC",
            "one_time_starts_at": starts_at,
            "one_time_ends_at": ends_at,
        },
    )

    assert schedule.schedule_type == "one_time"
    assert schedule.one_time_starts_at == starts_at
    assert schedule.one_time_ends_at == ends_at
    assert schedule.effective_from is None
    assert schedule.days_of_week is None


def test_create_queue_template(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)

    template = create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    assert template.id is not None
    assert template.business_id == business.id
    assert template.schedule_id == schedule.id
    assert template.name == "General Queue"
    assert template.is_active is True
    assert template.revoked_at is None


def test_create_queue_template_rejects_empty_name(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)

    with pytest.raises(InvalidQueueDataError):
        create_queue_template(
            db=db,
            business_id=business.id,
            schedule_id=schedule.id,
            template_data={
                "name": "   ",
            },
        )


def test_create_queue_template_rejects_another_business_schedule(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)

    schedule = create_recurring_schedule(
        db,
        first_business.id,
    )

    with pytest.raises(QueueNotFoundError):
        create_queue_template(
            db=db,
            business_id=second_business.id,
            schedule_id=schedule.id,
            template_data={
                "name": "Unauthorized Queue",
            },
        )


def test_get_and_list_queue_schedules(db):
    _, business = create_test_business(db)

    schedule = create_recurring_schedule(
        db,
        business.id,
    )

    retrieved = get_queue_schedule(
        db,
        business.id,
        schedule.id,
    )

    schedules = list_queue_schedules(
        db,
        business.id,
    )

    assert retrieved.id == schedule.id
    assert len(schedules) == 1
    assert schedules[0].id == schedule.id


def test_list_queue_templates(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)

    first = create_test_queue(
        db,
        business.id,
        schedule.id,
        "General Queue",
    )

    second = create_test_queue(
        db,
        business.id,
        schedule.id,
        "Priority Queue",
    )

    templates = list_queue_templates(
        db,
        business.id,
        schedule.id,
    )

    assert len(templates) == 2
    assert {template.id for template in templates} == {
        first.id,
        second.id,
    }


def test_update_queue_schedule_does_not_change_existing_session(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    original_start = queue_session.starts_at

    updated_schedule = update_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_id=schedule.id,
        schedule_data={
            "start_time": time(10, 0),
            "end_time": time(18, 0),
        },
    )

    existing_session = get_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    assert updated_schedule.start_time == time(10, 0)
    assert existing_session.starts_at == original_start


def test_update_queue_schedule_rejects_empty_update(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)

    with pytest.raises(InvalidQueueDataError):
        update_queue_schedule(
            db=db,
            business_id=business.id,
            schedule_id=schedule.id,
            schedule_data={},
        )


def test_update_queue_template(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)
    template = create_test_queue(db, business.id, schedule.id)

    updated = update_queue_template(
        db=db,
        business_id=business.id,
        template_id=template.id,
        template_data={
            "name": "Updated Queue",
            "description": "Updated description",
        },
    )

    assert updated.name == "Updated Queue"
    assert updated.description == "Updated description"


def test_update_queue_template_can_clear_description(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)
    template = create_test_queue(db, business.id, schedule.id)

    updated = update_queue_template(
        db=db,
        business_id=business.id,
        template_id=template.id,
        template_data={
            "description": None,
        },
    )

    assert updated.description is None


def test_deactivate_and_activate_queue_template(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)
    template = create_test_queue(db, business.id, schedule.id)

    deactivated = deactivate_queue_template(
        db,
        business.id,
        template.id,
    )

    assert deactivated.is_active is False
    assert deactivated.deactivated_at is not None

    activated = activate_queue_template(
        db,
        business.id,
        template.id,
    )

    assert activated.is_active is True
    assert activated.deactivated_at is None


def test_revoked_queue_template_cannot_be_reactivated(db):
    _, business = create_test_business(db)
    schedule = create_recurring_schedule(db, business.id)
    template = create_test_queue(db, business.id, schedule.id)

    revoked = revoke_queue_template(
        db,
        business.id,
        template.id,
    )

    assert revoked.is_active is False
    assert revoked.revoked_at is not None

    with pytest.raises(QueueStateError):
        activate_queue_template(
            db,
            business.id,
            template.id,
        )


def test_generate_recurring_queue_session(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    template = create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    assert queue_session is not None
    assert queue_session.business_id == business.id
    assert queue_session.schedule_id == schedule.id
    assert queue_session.session_date == target_date
    assert queue_session.status == "scheduled"

    session_queues = list_session_queues(
        db,
        business.id,
        queue_session.id,
    )

    assert len(session_queues) == 1
    assert session_queues[0].queue_template_id == template.id
    assert session_queues[0].name == template.name
    assert session_queues[0].status == "scheduled"


def test_generate_queue_session_is_idempotent(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    first = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    second = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    assert first.id == second.id

    sessions = list_queue_sessions(
        db,
        business.id,
        schedule.id,
    )

    assert len(sessions) == 1


def test_generate_session_returns_none_for_unscheduled_day(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    next_date = target_date + timedelta(days=1)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        next_date,
    )

    assert queue_session is None


def test_generate_session_returns_none_without_active_templates(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    template = create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    deactivate_queue_template(
        db,
        business.id,
        template.id,
    )

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    assert queue_session is None


def test_generate_session_does_not_use_deactivated_schedule(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    schedule.is_active = False
    db.commit()

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    assert queue_session is None


def test_generated_queue_is_a_snapshot_of_template(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    template = create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    session_queues = list_session_queues(
        db,
        business.id,
        queue_session.id,
    )

    original_session_queue = session_queues[0]

    update_queue_template(
        db=db,
        business_id=business.id,
        template_id=template.id,
        template_data={
            "name": "Renamed Template",
        },
    )

    db.refresh(original_session_queue)

    assert original_session_queue.name == "General Queue"


def test_one_time_schedule_generates_only_on_start_date(db):
    _, business = create_test_business(db)

    starts_at = datetime(
        2027, 1, 15, 10, 0,
        tzinfo=timezone.utc,
    )

    ends_at = datetime(
        2027, 1, 15, 18, 0,
        tzinfo=timezone.utc,
    )

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "One-time Event",
            "schedule_type": "one_time",
            "timezone": "UTC",
            "one_time_starts_at": starts_at,
            "one_time_ends_at": ends_at,
        },
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        date(2027, 1, 15),
    )

    assert queue_session is not None
    assert queue_session.session_date == date(2027, 1, 15)
    assert queue_session.starts_at == starts_at
    assert queue_session.ends_at == ends_at

    another_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        date(2027, 1, 16),
    )

    assert another_session is None


def test_update_queue_session(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    new_start = queue_session.starts_at.replace(hour=10)
    new_end = queue_session.ends_at.replace(hour=18)

    updated = update_queue_session(
        db=db,
        business_id=business.id,
        session_id=queue_session.id,
        session_data={
            "starts_at": new_start,
            "ends_at": new_end,
        },
    )

    assert updated.starts_at == new_start
    assert updated.ends_at == new_end


def test_update_session_queue_independently(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    session_queues = list_session_queues(
        db,
        business.id,
        queue_session.id,
    )

    session_queue = session_queues[0]

    updated = update_session_queue(
        db=db,
        business_id=business.id,
        session_queue_id=session_queue.id,
        queue_data={
            "name": "Today's Priority Queue",
        },
    )

    assert updated.name == "Today's Priority Queue"

    template = get_queue_template(
        db,
        business.id,
        session_queue.queue_template_id,
    )

    assert template.name == "General Queue"


def test_session_lifecycle_start_pause_resume_complete(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    started = start_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    assert started.status == "active"
    assert started.started_at is not None

    paused = pause_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    assert paused.status == "paused"

    resumed = resume_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    assert resumed.status == "active"

    completed = complete_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    assert completed.status == "completed"
    assert completed.completed_at is not None


def test_session_cannot_be_completed_before_starting(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    with pytest.raises(QueueStateError):
        complete_queue_session(
            db,
            business.id,
            queue_session.id,
        )


def test_end_queue_session_requires_reason(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    with pytest.raises(InvalidQueueDataError):
        end_queue_session(
            db,
            business.id,
            queue_session.id,
            "   ",
        )


def test_end_queue_session_stores_reason(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    ended = end_queue_session(
        db,
        business.id,
        queue_session.id,
        "  Emergency closure  ",
    )

    assert ended.status == "ended"
    assert ended.ended_at is not None
    assert ended.ended_reason == "Emergency closure"


def test_cancel_queue_session(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    cancelled = cancel_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    assert cancelled.status == "cancelled"


def test_completed_session_is_read_only(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    start_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    complete_queue_session(
        db,
        business.id,
        queue_session.id,
    )

    with pytest.raises(QueueStateError):
        update_queue_session(
            db=db,
            business_id=business.id,
            session_id=queue_session.id,
            session_data={
                "starts_at": datetime.now(timezone.utc),
            },
        )


def test_session_queue_lifecycle(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    session_queue = list_session_queues(
        db,
        business.id,
        queue_session.id,
    )[0]

    started = start_session_queue(
        db,
        business.id,
        session_queue.id,
    )

    assert started.status == "active"
    assert started.started_at is not None

    paused = pause_session_queue(
        db,
        business.id,
        session_queue.id,
    )

    assert paused.status == "paused"

    resumed = resume_session_queue(
        db,
        business.id,
        session_queue.id,
    )

    assert resumed.status == "active"

    completed = complete_session_queue(
        db,
        business.id,
        session_queue.id,
    )

    assert completed.status == "completed"
    assert completed.completed_at is not None


def test_end_session_queue_stores_reason(db):
    _, business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        business.id,
        target_date,
    )

    create_test_queue(db, business.id, schedule.id)

    queue_session = create_generated_session(
        db,
        business.id,
        schedule.id,
        target_date,
    )

    session_queue = list_session_queues(
        db,
        business.id,
        queue_session.id,
    )[0]

    ended = end_session_queue(
        db,
        business.id,
        session_queue.id,
        "Staff unavailable",
    )

    assert ended.status == "ended"
    assert ended.ended_at is not None
    assert ended.ended_reason == "Staff unavailable"


def test_other_business_cannot_access_queue_schedule(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)

    schedule = create_recurring_schedule(
        db,
        first_business.id,
    )

    with pytest.raises(QueueNotFoundError):
        get_queue_schedule(
            db,
            second_business.id,
            schedule.id,
        )


def test_other_business_cannot_access_queue_session(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)
    target_date = date.today()

    schedule = create_recurring_schedule(
        db,
        first_business.id,
        target_date,
    )

    create_test_queue(
        db,
        first_business.id,
        schedule.id,
    )

    queue_session = create_generated_session(
        db,
        first_business.id,
        schedule.id,
        target_date,
    )

    with pytest.raises(QueueNotFoundError):
        get_queue_session(
            db,
            second_business.id,
            queue_session.id,
        )


def test_concurrent_session_generation_creates_only_one_session(
    test_session_factory,
):
    target_date = date.today()

    with test_session_factory() as db:
        user, business = create_test_business(db)
        user_id = user.id
        business_id = business.id
        db.commit()

        schedule = create_recurring_schedule(
            db,
            business_id,
            target_date,
        )

        schedule_id = schedule.id

        create_test_queue(
            db,
            business_id,
            schedule_id,
        )

    barrier = Barrier(2)

    def generate_concurrently():
        with test_session_factory() as db:
            barrier.wait()

            queue_session = generate_queue_session(
                db=db,
                business_id=business_id,
                schedule_id=schedule_id,
                session_date=target_date,
            )

            return queue_session.id

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(generate_concurrently)
            second = executor.submit(generate_concurrently)

            first_id = first.result()
            second_id = second.result()

        assert first_id == second_id

        with test_session_factory() as db:
            sessions = db.scalars(
                select(QueueSession).where(
                    QueueSession.business_id == business_id,
                    QueueSession.schedule_id == schedule_id,
                    QueueSession.session_date == target_date,
                )
            ).all()

            assert len(sessions) == 1

            session_queues = db.scalars(
                select(SessionQueue).where(
                    SessionQueue.session_id == first_id
                )
            ).all()

            assert len(session_queues) == 1

    finally:
        with test_session_factory() as db:
            db.execute(
                delete(SessionQueue).where(
                    SessionQueue.business_id == business_id
                )
            )

            db.execute(
                delete(QueueSession).where(
                    QueueSession.business_id == business_id
                )
            )

            db.execute(
                delete(QueueTemplate).where(
                    QueueTemplate.business_id == business_id
                )
            )

            db.execute(
                delete(QueueSchedule).where(
                    QueueSchedule.business_id == business_id
                )
            )

            db.execute(
                delete(AuditLog).where(
                    AuditLog.business_id == business_id
                )
            )

            db.execute(
                delete(Business).where(
                    Business.id == business_id
                )
            )

            db.execute(
                delete(User).where(
                    User.id == user_id
                )
            )

            db.commit()

# -------------------------------------------------------------------
# Queue API integration tests
# -------------------------------------------------------------------


@pytest.fixture
def queue_client(db, monkeypatch):
    def override_get_db():
        yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db,
    )

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def create_authenticated_queue_business(db, email):
    password = "QueueLess@Secure123"

    user = User(
        full_name="Queue Test Owner",
        email=email,
        password_hash=hash_password(password),
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    business = Business(
        owner_id=user.id,
        name="Queue Test Business",
        category="Retail",
        is_active=True,
    )

    db.add(business)
    db.flush()

    return user, business, password


def authenticate_queue_user(client, email, password):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        ),
    }


def create_api_recurring_schedule(
    client,
    headers,
    target_date=None,
):
    target_date = target_date or date.today()

    response = client.post(
        "/api/v1/queues/schedules",
        json={
            "name": "Daily Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": target_date.isoformat(),
            "days_of_week": [target_date.weekday()],
            "start_time": "00:00:00",
            "end_time": "23:59:59",
        },
        headers=headers,
    )

    assert response.status_code == 201

    return response.json()


def create_api_queue_template(
    client,
    headers,
    schedule_id,
):
    response = client.post(
        f"/api/v1/queues/schedules/{schedule_id}/templates",
        json={
            "name": "General Queue",
            "description": "General customer queue",
        },
        headers=headers,
    )

    assert response.status_code == 201

    return response.json()


def test_queue_endpoints_reject_unauthenticated_requests(
    queue_client,
):
    responses = [
        queue_client.post(
            "/api/v1/queues/schedules",
            json={
                "name": "Daily Operations",
                "schedule_type": "recurring",
                "timezone": "UTC",
                "effective_from": date.today().isoformat(),
                "days_of_week": [date.today().weekday()],
                "start_time": "00:00:00",
                "end_time": "23:59:59",
            },
        ),
        queue_client.get(
            "/api/v1/queues/schedules",
        ),
        queue_client.get(
            "/api/v1/queues/sessions",
        ),
    ]

    assert all(
        response.status_code == 401
        for response in responses
    )


def test_queue_endpoints_reject_user_without_business(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-no-business@example.com",
    )

    # Remove the business so the authenticated user has none.
    business = db.scalar(
        select(Business).where(Business.owner_id == user.id)
    )

    db.execute(
        delete(AuditLog).where(
            AuditLog.business_id == business.id
        )
    )

    db.query(Business).filter(
        Business.owner_id == user.id
    ).delete()

    db.flush()

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    response = queue_client.get(
        "/api/v1/queues/schedules",
        headers=headers,
    )

    assert response.status_code == 404


def test_queue_schedule_and_template_api_endpoints(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-schedule-api@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    # Create schedule.
    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
    )

    schedule_id = schedule["id"]

    assert schedule["name"] == "Daily Operations"
    assert schedule["schedule_type"] == "recurring"
    assert schedule["is_active"] is True

    # List schedules.
    response = queue_client.get(
        "/api/v1/queues/schedules",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Get schedule.
    response = queue_client.get(
        f"/api/v1/queues/schedules/{schedule_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == schedule_id

    # Update schedule.
    response = queue_client.patch(
        f"/api/v1/queues/schedules/{schedule_id}",
        json={
            "name": "Updated Daily Operations",
            "start_time": "10:00:00",
            "end_time": "18:00:00",
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Daily Operations"
    assert response.json()["start_time"] == "10:00:00"

    # Create queue template.
    template = create_api_queue_template(
        queue_client,
        headers,
        schedule_id,
    )

    template_id = template["id"]

    assert template["name"] == "General Queue"
    assert template["is_active"] is True

    # List templates.
    response = queue_client.get(
        f"/api/v1/queues/schedules/{schedule_id}/templates",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Get template.
    response = queue_client.get(
        f"/api/v1/queues/templates/{template_id}",
        headers=headers,
    )

    assert response.status_code == 200

    # Update template.
    response = queue_client.patch(
        f"/api/v1/queues/templates/{template_id}",
        json={
            "name": "Priority Queue",
            "description": "Priority customers",
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Priority Queue"

    # Deactivate template.
    response = queue_client.post(
        f"/api/v1/queues/templates/{template_id}/deactivate",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # Activate template.
    response = queue_client.post(
        f"/api/v1/queues/templates/{template_id}/activate",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is True

    # Revoke template.
    response = queue_client.post(
        f"/api/v1/queues/templates/{template_id}/revoke",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["revoked_at"] is not None

    # A revoked template cannot be reactivated.
    response = queue_client.post(
        f"/api/v1/queues/templates/{template_id}/activate",
        headers=headers,
    )

    assert response.status_code == 409


def test_queue_schedule_api_rejects_invalid_configuration(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-invalid-schedule@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    response = queue_client.post(
        "/api/v1/queues/schedules",
        json={
            "name": "Invalid Schedule",
            "schedule_type": "recurring",
            "timezone": "Invalid/Timezone",
            "effective_from": date.today().isoformat(),
            "days_of_week": [date.today().weekday()],
            "start_time": "00:00:00",
            "end_time": "23:59:59",
        },
        headers=headers,
    )

    assert response.status_code == 422


def test_queue_session_and_individual_queue_api_endpoints(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-session-api@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    template = create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    # Generate today's session.
    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    queue_session = response.json()
    session_id = queue_session["id"]

    assert queue_session["status"] == "scheduled"

    # Generate again: should return the same session.
    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == session_id

    # List sessions.
    response = queue_client.get(
        "/api/v1/queues/sessions",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Get session.
    response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}",
        headers=headers,
    )

    assert response.status_code == 200

    # Get queues belonging to the session.
    response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}/queues",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    session_queue = response.json()[0]
    session_queue_id = session_queue["id"]

    assert session_queue["queue_template_id"] == template["id"]
    assert session_queue["name"] == template["name"]

    # Update the session's time window.
    new_start = datetime(
        2026, 12, 1, 10, 0,
        tzinfo=timezone.utc,
    )

    new_end = datetime(
        2026, 12, 1, 18, 0,
        tzinfo=timezone.utc,
    )

    response = queue_client.patch(
        f"/api/v1/queues/sessions/{session_id}",
        json={
            "starts_at": new_start.isoformat(),
            "ends_at": new_end.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    # Update an individual queue independently.
    response = queue_client.patch(
        f"/api/v1/queues/session-queues/{session_queue_id}",
        json={
            "name": "Today's Priority Queue",
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Today's Priority Queue"

    # The queue template itself remains unchanged.
    response = queue_client.get(
        f"/api/v1/queues/templates/{template['id']}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "General Queue"

    # Start, pause, resume and complete the session.
    for action, expected_status in [
        ("start", "active"),
        ("pause", "paused"),
        ("resume", "active"),
        ("complete", "completed"),
    ]:
        response = queue_client.post(
            f"/api/v1/queues/sessions/{session_id}/{action}",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["status"] == expected_status

    # Completed sessions are read-only.
    response = queue_client.patch(
        f"/api/v1/queues/sessions/{session_id}",
        json={
            "starts_at": new_start.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 409


def test_session_queue_lifecycle_api_endpoints(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-individual-lifecycle@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    session_id = response.json()["id"]

    response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}/queues",
        headers=headers,
    )

    assert response.status_code == 200

    session_queue_id = response.json()[0]["id"]

    for action, expected_status in [
        ("start", "active"),
        ("pause", "paused"),
        ("resume", "active"),
        ("complete", "completed"),
    ]:
        response = queue_client.post(
            (
                f"/api/v1/queues/session-queues/"
                f"{session_queue_id}/{action}"
            ),
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["status"] == expected_status


def test_end_queue_session_api_requires_reason(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-end-session@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    session_id = response.json()["id"]

    response = queue_client.post(
        f"/api/v1/queues/sessions/{session_id}/end",
        json={
            "reason": "   ",
        },
        headers=headers,
    )

    # Pydantic rejects a reason containing only whitespace
    # only if additional validation exists; the service also
    # rejects it after request parsing.
    assert response.status_code == 422

    response = queue_client.post(
        f"/api/v1/queues/sessions/{session_id}/end",
        json={
            "reason": "Emergency closure",
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ended"
    assert response.json()["ended_reason"] == "Emergency closure"


def test_business_cannot_access_another_business_queue_resources(
    queue_client,
    db,
):
    first_user, _, first_password = create_authenticated_queue_business(
        db,
        "queue-first-business@example.com",
    )

    second_user, _, second_password = create_authenticated_queue_business(
        db,
        "queue-second-business@example.com",
    )

    first_headers = authenticate_queue_user(
        queue_client,
        first_user.email,
        first_password,
    )

    second_headers = authenticate_queue_user(
        queue_client,
        second_user.email,
        second_password,
    )

    schedule = create_api_recurring_schedule(
        queue_client,
        first_headers,
    )

    template = create_api_queue_template(
        queue_client,
        first_headers,
        schedule["id"],
    )

    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": date.today().isoformat(),
        },
        headers=first_headers,
    )

    assert response.status_code == 200

    session_id = response.json()["id"]

    # The second business cannot read the first business's schedule.
    response = queue_client.get(
        f"/api/v1/queues/schedules/{schedule['id']}",
        headers=second_headers,
    )

    assert response.status_code == 404

    # The second business cannot read the first business's template.
    response = queue_client.get(
        f"/api/v1/queues/templates/{template['id']}",
        headers=second_headers,
    )

    assert response.status_code == 404

    # The second business cannot read the first business's session.
    response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}",
        headers=second_headers,
    )

    assert response.status_code == 404

    # The second business cannot modify the first business's schedule.
    response = queue_client.patch(
        f"/api/v1/queues/schedules/{schedule['id']}",
        json={
            "name": "Unauthorized Modification",
        },
        headers=second_headers,
    )

    assert response.status_code == 404

def test_generate_upcoming_recurring_queue_sessions(db):
    now = datetime.now(timezone.utc).replace(
        hour=12,
        minute=0,
        second=0,
        microsecond=0,
    )

    _, business = create_test_business(db)

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "Daily Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": now.date(),
            "effective_until": None,
            "days_of_week": list(range(7)),
            "start_time": time(0, 0),
            "end_time": time(23, 59),
        },
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    processed = generate_upcoming_queue_sessions(
        db=db,
        now=now,
        horizon_days=3,
    )

    sessions = db.scalars(
        select(QueueSession).where(
            QueueSession.schedule_id == schedule.id,
        )
    ).all()

    assert processed == 3
    assert len(sessions) == 3
    assert {
        session.session_date for session in sessions
    } == {
        now.date(),
        now.date() + timedelta(days=1),
        now.date() + timedelta(days=2),
    }


def test_generate_upcoming_one_time_queue_session(db):
    now = datetime.now(timezone.utc)

    _, business = create_test_business(db)

    starts_at = now + timedelta(days=2)
    ends_at = starts_at + timedelta(hours=4)

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "One-time Event",
            "schedule_type": "one_time",
            "timezone": "UTC",
            "one_time_starts_at": starts_at,
            "one_time_ends_at": ends_at,
        },
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    processed = generate_upcoming_queue_sessions(
        db=db,
        now=now,
        horizon_days=7,
    )

    sessions = db.scalars(
        select(QueueSession).where(
            QueueSession.schedule_id == schedule.id,
        )
    ).all()

    assert processed == 1
    assert len(sessions) == 1
    assert sessions[0].session_date == starts_at.date()


def test_generate_upcoming_sessions_respects_schedule_timezone(db):
    now = datetime(
        2026,
        12,
        1,
        23,
        30,
        tzinfo=timezone.utc,
    )

    local_date = date(2026, 12, 2)

    _, business = create_test_business(db)

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "Pakistan Operations",
            "schedule_type": "recurring",
            "timezone": "Asia/Karachi",
            "effective_from": local_date,
            "effective_until": None,
            "days_of_week": [local_date.weekday()],
            "start_time": time(0, 0),
            "end_time": time(23, 59),
        },
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    processed = generate_upcoming_queue_sessions(
        db=db,
        now=now,
        horizon_days=1,
    )

    queue_session = db.scalar(
        select(QueueSession).where(
            QueueSession.schedule_id == schedule.id,
        )
    )

    assert processed == 1
    assert queue_session is not None
    assert queue_session.session_date == local_date


def test_generate_upcoming_sessions_skips_expired_schedule(db):
    now = datetime.now(timezone.utc).replace(
        hour=12,
        minute=0,
        second=0,
        microsecond=0,
    )

    _, business = create_test_business(db)

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "Expired Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": now.date(),
            "effective_until": None,
            "days_of_week": [now.weekday()],
            "start_time": time(8, 0),
            "end_time": time(9, 0),
        },
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    processed = generate_upcoming_queue_sessions(
        db=db,
        now=now,
        horizon_days=1,
    )

    queue_session = db.scalar(
        select(QueueSession).where(
            QueueSession.schedule_id == schedule.id,
        )
    )

    assert processed == 0
    assert queue_session is None


def test_generate_upcoming_sessions_is_idempotent(db):
    now = datetime.now(timezone.utc).replace(
        hour=12,
        minute=0,
        second=0,
        microsecond=0,
    )

    _, business = create_test_business(db)

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "Daily Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": now.date(),
            "effective_until": None,
            "days_of_week": [now.weekday()],
            "start_time": time(0, 0),
            "end_time": time(23, 59),
        },
    )

    create_test_queue(
        db,
        business.id,
        schedule.id,
    )

    first_run = generate_upcoming_queue_sessions(
        db=db,
        now=now,
        horizon_days=1,
    )

    second_run = generate_upcoming_queue_sessions(
        db=db,
        now=now,
        horizon_days=1,
    )

    sessions = db.scalars(
        select(QueueSession).where(
            QueueSession.schedule_id == schedule.id,
        )
    ).all()

    assert first_run == 1
    assert second_run == 1
    assert len(sessions) == 1


def test_public_queue_api_returns_scheduled_and_active_status(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-public-api@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    # Use a full-day window so the public queue remains available
    # regardless of the time at which the test runs.
    response = queue_client.post(
        "/api/v1/queues/schedules",
        json={
            "name": "Public Queue Schedule",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": target_date.isoformat(),
            "days_of_week": [target_date.weekday()],
            "start_time": "00:00:00",
            "end_time": "23:59:00",
        },
        headers=headers,
    )

    assert response.status_code == 201
    schedule_id = response.json()["id"]

    template = create_api_queue_template(
        queue_client,
        headers,
        schedule_id,
    )

    template_id = template["id"]

    # Before session generation, the public queue should expose
    # the upcoming scheduled session.
    response = queue_client.get(
        f"/api/v1/queues/public/{template_id}",
    )

    assert response.status_code == 200
    assert response.json()["business_name"] == "Queue Test Business"
    assert response.json()["queue_name"] == "General Queue"
    assert response.json()["status"] == "scheduled"
    assert response.json()["is_accepting_customers"] is False
    assert response.json()["waiting_count"] == 0

    # Generate today's session.
    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule_id}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    session_id = response.json()["id"]

    session_queues_response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}/queues",
        headers=headers,
    )

    assert session_queues_response.status_code == 200
    session_queue_id = session_queues_response.json()[0]["id"]

    # Both the session and its individual queue must be active
    # before the public queue reports that it is accepting customers.
    for path in [
        f"/api/v1/queues/sessions/{session_id}/start",
        f"/api/v1/queues/session-queues/{session_queue_id}/start",
    ]:
        response = queue_client.post(
            path,
            headers=headers,
        )
        assert response.status_code == 200

    response = queue_client.get(
        f"/api/v1/queues/public/{template_id}",
    )

    assert response.status_code == 200
    assert response.json()["status"] == "active"
    assert response.json()["is_accepting_customers"] is True
    assert response.json()["currently_serving_token"] is None
    assert response.json()["waiting_count"] == 0


def test_queue_schedule_lifecycle_api_endpoints(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-schedule-lifecycle@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
    )

    schedule_id = schedule["id"]

    # Deactivate schedule.
    response = queue_client.post(
        f"/api/v1/queues/schedules/{schedule_id}/deactivate",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # Activate schedule.
    response = queue_client.post(
        f"/api/v1/queues/schedules/{schedule_id}/activate",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is True

    # Revoke schedule.
    response = queue_client.post(
        f"/api/v1/queues/schedules/{schedule_id}/revoke",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert response.json()["revoked_at"] is not None

    # Revocation is irreversible through the normal API.
    response = queue_client.post(
        f"/api/v1/queues/schedules/{schedule_id}/activate",
        headers=headers,
    )

    assert response.status_code == 409


def test_queue_session_cancel_api_endpoint(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-session-cancel@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    session_id = response.json()["id"]

    response = queue_client.post(
        f"/api/v1/queues/sessions/{session_id}/cancel",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_session_queue_get_end_and_cancel_api_endpoints(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-session-queue-actions@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    first_template = create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    # Create a second queue so we can test ending and cancelling
    # independently within the same session.
    response = queue_client.post(
        f"/api/v1/queues/schedules/{schedule['id']}/templates",
        json={
            "name": "Priority Queue",
            "description": "Priority customers",
        },
        headers=headers,
    )

    assert response.status_code == 201
    second_template = response.json()

    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    session_id = response.json()["id"]

    response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}/queues",
        headers=headers,
    )

    assert response.status_code == 200

    session_queues = response.json()
    assert len(session_queues) == 2

    queues_by_template = {
        queue["queue_template_id"]: queue
        for queue in session_queues
    }

    first_queue_id = queues_by_template[first_template["id"]]["id"]
    second_queue_id = queues_by_template[second_template["id"]]["id"]

    # Get an individual session queue.
    response = queue_client.get(
        f"/api/v1/queues/session-queues/{first_queue_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == first_queue_id

    # End the first queue.
    response = queue_client.post(
        f"/api/v1/queues/session-queues/{first_queue_id}/end",
        json={
            "reason": "Staff unavailable",
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ended"
    assert response.json()["ended_reason"] == "Staff unavailable"

    # Cancel the second queue while it is still scheduled.
    response = queue_client.post(
        f"/api/v1/queues/session-queues/{second_queue_id}/cancel",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_generate_queue_session_api_rejects_missing_or_unscheduled_date(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-generation-validation@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    endpoint = (
        f"/api/v1/queues/schedules/{schedule['id']}"
        "/sessions/generate"
    )

    # The required session_date query parameter is missing.
    response = queue_client.post(
        endpoint,
        headers=headers,
    )

    assert response.status_code == 422

    # Tomorrow is not included in this schedule's weekdays.
    unscheduled_date = target_date + timedelta(days=1)

    response = queue_client.post(
        endpoint,
        params={
            "session_date": unscheduled_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 404


def test_queue_api_returns_404_for_nonexistent_resources(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-missing-resources@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    missing_id = str(uuid4())

    paths = [
        f"/api/v1/queues/schedules/{missing_id}",
        f"/api/v1/queues/templates/{missing_id}",
        f"/api/v1/queues/sessions/{missing_id}",
        f"/api/v1/queues/sessions/{missing_id}/queues",
        f"/api/v1/queues/session-queues/{missing_id}",
        f"/api/v1/queues/public/{missing_id}",
    ]

    for path in paths:
        response = queue_client.get(
            path,
            headers=headers if "/public/" not in path else None,
        )

        assert response.status_code == 404, (
            f"Expected 404 for {path}, "
            f"received {response.status_code}: {response.text}"
        )

def test_list_queue_sessions_api_filters_by_schedule(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-session-filter@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    today = date.today()
    tomorrow = today + timedelta(days=1)

    first_schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        today,
    )

    second_schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        tomorrow,
    )

    for schedule in [first_schedule, second_schedule]:
        create_api_queue_template(
            queue_client,
            headers,
            schedule["id"],
        )

        response = queue_client.post(
            (
                f"/api/v1/queues/schedules/{schedule['id']}"
                "/sessions/generate"
            ),
            params={
                "session_date": (
                    today.isoformat()
                    if schedule["id"] == first_schedule["id"]
                    else tomorrow.isoformat()
                ),
            },
            headers=headers,
        )

        assert response.status_code == 200

    response = queue_client.get(
        "/api/v1/queues/sessions",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2

    response = queue_client.get(
        "/api/v1/queues/sessions",
        params={
            "schedule_id": first_schedule["id"],
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["schedule_id"] == first_schedule["id"]

    response = queue_client.get(
        "/api/v1/queues/sessions",
        params={
            "schedule_id": second_schedule["id"],
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["schedule_id"] == second_schedule["id"]


def test_public_queue_api_returns_paused_status(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-public-paused@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    target_date = date.today()

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
        target_date,
    )

    template = create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    response = queue_client.post(
        (
            f"/api/v1/queues/schedules/{schedule['id']}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    session_id = response.json()["id"]

    response = queue_client.get(
        f"/api/v1/queues/sessions/{session_id}/queues",
        headers=headers,
    )

    assert response.status_code == 200

    session_queue_id = response.json()[0]["id"]

    now = datetime.now(timezone.utc)

    starts_at = (now - timedelta(hours=1)).isoformat()
    ends_at = (now + timedelta(hours=2)).isoformat()

    response = queue_client.patch(
        f"/api/v1/queues/sessions/{session_id}",
        json={
            "starts_at": starts_at,
            "ends_at": ends_at,
        },
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.patch(
        f"/api/v1/queues/session-queues/{session_queue_id}",
        json={
            "starts_at": starts_at,
            "ends_at": ends_at,
        },
        headers=headers,
    )

    assert response.status_code == 200

    # Start both the session and individual queue.
    response = queue_client.post(
        f"/api/v1/queues/sessions/{session_id}/start",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.post(
        f"/api/v1/queues/session-queues/{session_queue_id}/start",
        headers=headers,
    )

    assert response.status_code == 200

    # Pausing the session should pause the public queue.
    response = queue_client.post(
        f"/api/v1/queues/sessions/{session_id}/pause",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.get(
        f"/api/v1/queues/public/{template['id']}",
    )

    assert response.status_code == 200
    assert response.json()["status"] == "paused"
    assert response.json()["is_accepting_customers"] is False

    # Resume the session and pause only the individual queue.
    response = queue_client.post(
        f"/api/v1/queues/sessions/{session_id}/resume",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.post(
        f"/api/v1/queues/session-queues/{session_queue_id}/pause",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.get(
        f"/api/v1/queues/public/{template['id']}",
    )

    assert response.status_code == 200
    assert response.json()["status"] == "paused"
    assert response.json()["is_accepting_customers"] is False


def test_public_queue_api_hides_deactivated_and_revoked_resources(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-public-lifecycle@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    schedule = create_api_recurring_schedule(
        queue_client,
        headers,
    )

    template = create_api_queue_template(
        queue_client,
        headers,
        schedule["id"],
    )

    public_url = f"/api/v1/queues/public/{template['id']}"

    # A deactivated template is no longer publicly accessible.
    response = queue_client.post(
        f"/api/v1/queues/templates/{template['id']}/deactivate",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.get(public_url)

    assert response.status_code == 404

    # Reactivate and then permanently revoke the template.
    response = queue_client.post(
        f"/api/v1/queues/templates/{template['id']}/activate",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.post(
        f"/api/v1/queues/templates/{template['id']}/revoke",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.get(public_url)

    assert response.status_code == 404

    # A revoked schedule must also hide its public queues.
    second_schedule = create_api_recurring_schedule(
        queue_client,
        headers,
    )

    second_template = create_api_queue_template(
        queue_client,
        headers,
        second_schedule["id"],
    )

    response = queue_client.post(
        f"/api/v1/queues/schedules/{second_schedule['id']}/deactivate",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.get(
        f"/api/v1/queues/public/{second_template['id']}",
    )

    assert response.status_code == 404

    response = queue_client.post(
        f"/api/v1/queues/schedules/{second_schedule['id']}/activate",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.post(
        f"/api/v1/queues/schedules/{second_schedule['id']}/revoke",
        headers=headers,
    )

    assert response.status_code == 200

    response = queue_client.get(
        f"/api/v1/queues/public/{second_template['id']}",
    )

    assert response.status_code == 404


def test_queue_api_returns_404_for_missing_resources_on_write_operations(
    queue_client,
    db,
):
    user, _, password = create_authenticated_queue_business(
        db,
        "queue-missing-write-resources@example.com",
    )

    headers = authenticate_queue_user(
        queue_client,
        user.email,
        password,
    )

    missing_id = str(uuid4())

    requests = [
        (
            "patch",
            f"/schedules/{missing_id}",
            {"json": {"name": "Updated Schedule"}},
        ),
        (
            "post",
            f"/schedules/{missing_id}/deactivate",
            {},
        ),
        (
            "post",
            f"/schedules/{missing_id}/activate",
            {},
        ),
        (
            "post",
            f"/schedules/{missing_id}/revoke",
            {},
        ),
        (
            "post",
            f"/schedules/{missing_id}/templates",
            {"json": {"name": "Missing Queue"}},
        ),
        (
            "get",
            f"/schedules/{missing_id}/templates",
            {},
        ),
        (
            "post",
            f"/schedules/{missing_id}/sessions/generate",
            {"params": {"session_date": date.today().isoformat()}},
        ),
        (
            "patch",
            f"/templates/{missing_id}",
            {"json": {"name": "Updated Template"}},
        ),
        (
            "post",
            f"/templates/{missing_id}/deactivate",
            {},
        ),
        (
            "post",
            f"/templates/{missing_id}/activate",
            {},
        ),
        (
            "post",
            f"/templates/{missing_id}/revoke",
            {},
        ),
        (
            "patch",
            f"/sessions/{missing_id}",
            {
                "json": {
                    "starts_at": datetime.now(timezone.utc).isoformat(),
                },
            },
        ),
        (
            "get",
            f"/sessions/{missing_id}/queues",
            {},
        ),
        (
            "post",
            f"/sessions/{missing_id}/start",
            {},
        ),
        (
            "post",
            f"/sessions/{missing_id}/pause",
            {},
        ),
        (
            "post",
            f"/sessions/{missing_id}/resume",
            {},
        ),
        (
            "post",
            f"/sessions/{missing_id}/complete",
            {},
        ),
        (
            "post",
            f"/sessions/{missing_id}/end",
            {"json": {"reason": "Test closure"}},
        ),
        (
            "post",
            f"/sessions/{missing_id}/cancel",
            {},
        ),
        (
            "patch",
            f"/session-queues/{missing_id}",
            {"json": {"name": "Updated Queue"}},
        ),
        (
            "post",
            f"/session-queues/{missing_id}/start",
            {},
        ),
        (
            "post",
            f"/session-queues/{missing_id}/pause",
            {},
        ),
        (
            "post",
            f"/session-queues/{missing_id}/resume",
            {},
        ),
        (
            "post",
            f"/session-queues/{missing_id}/complete",
            {},
        ),
        (
            "post",
            f"/session-queues/{missing_id}/end",
            {"json": {"reason": "Test closure"}},
        ),
        (
            "post",
            f"/session-queues/{missing_id}/cancel",
            {},
        ),
    ]

    for method, path, kwargs in requests:
        response = getattr(queue_client, method)(
            f"/api/v1/queues{path}",
            headers=headers,
            **kwargs,
        )

        assert response.status_code == 404, (
            f"Expected 404 for {method.upper()} {path}, "
            f"received {response.status_code}: {response.text}"
        )

def test_handle_queue_error_reraises_unexpected_exception():
    from app.api.routes import queue as queue_routes

    error = RuntimeError("Unexpected queue service error.")

    with pytest.raises(RuntimeError) as exc_info:
        queue_routes._handle_queue_error(error)

    assert exc_info.value is error

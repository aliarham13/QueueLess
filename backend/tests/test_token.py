
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time
from threading import Barrier
from uuid import uuid4

import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, func, select

from app.db.models.business import Business
from app.db.models.audit import AuditLog
from app.db.models.customer import Customer
from app.db.models.queue import (
    QueueSchedule,
    QueueTemplate,
    QueueSession,
    SessionQueue,
)
from app.db.models.token import Token
from app.db.models.user import User

from app.services.queue import (
    create_queue_schedule,
    create_queue_template,
    generate_queue_session,
    start_queue_session,
    start_session_queue,
)

from app.services.token import (
    InvalidTokenDataError,
    TokenConflictError,
    TokenNotFoundError,
    TokenStateError,
    call_next_token,
    cancel_queue_token,
    complete_queue_token,
    create_walk_in_token,
    get_queue_token,
    list_queue_tokens,
    skip_queue_token,
    get_customer_token_tracking,
)


# -------------------------------------------------------------------
# Test helpers
# -------------------------------------------------------------------


def create_test_business(db):
    user = User(
        full_name="Token Test User",
        email=f"{uuid4()}@example.com",
        password_hash="test-password-hash",
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    business = Business(
        owner_id=user.id,
        name="Token Test Business",
        category="Retail",
        is_active=True,
    )

    db.add(business)
    db.flush()

    return user, business


def create_active_session_queue(
    db,
    business_id,
):
    target_date = date.today()

    schedule = create_queue_schedule(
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

    template = create_queue_template(
        db=db,
        business_id=business_id,
        schedule_id=schedule.id,
        template_data={
            "name": "General Queue",
            "description": "General customer queue",
        },
    )

    queue_session = generate_queue_session(
        db=db,
        business_id=business_id,
        schedule_id=schedule.id,
        session_date=target_date,
    )

    start_queue_session(
        db=db,
        business_id=business_id,
        session_id=queue_session.id,
    )

    session_queue = db.scalar(
        select(SessionQueue).where(
            SessionQueue.business_id == business_id,
            SessionQueue.session_id == queue_session.id,
            SessionQueue.queue_template_id == template.id,
        )
    )

    start_session_queue(
        db=db,
        business_id=business_id,
        session_queue_id=session_queue.id,
    )

    return queue_session, session_queue


def create_walk_in_tokens(
    db,
    business_id,
    session_queue_id,
    count,
):
    tokens = []

    for number in range(count):
        token = create_walk_in_token(
            db=db,
            business_id=business_id,
            session_queue_id=session_queue_id,
            token_data={
                "customer_name": f"Customer {number + 1}",
            },
        )

        tokens.append(token)

    return tokens


# -------------------------------------------------------------------
# Walk-in token creation tests
# -------------------------------------------------------------------


def test_create_walk_in_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db=db,
        business_id=business.id,
        session_queue_id=session_queue.id,
        token_data={
            "customer_name": "Ali",
            "customer_phone": "03001234567",
        },
    )

    assert token.id is not None
    assert token.business_id == business.id
    assert token.session_queue_id == session_queue.id
    assert token.customer_id is None
    assert token.token_number == 1
    assert token.customer_name == "Ali"
    assert token.customer_phone == "03001234567"
    assert token.status == "waiting"


def test_create_walk_in_token_trims_customer_details(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db=db,
        business_id=business.id,
        session_queue_id=session_queue.id,
        token_data={
            "customer_name": "  Ali  ",
            "customer_phone": "  03001234567  ",
        },
    )

    assert token.customer_name == "Ali"
    assert token.customer_phone == "03001234567"


def test_create_walk_in_token_without_phone(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db=db,
        business_id=business.id,
        session_queue_id=session_queue.id,
        token_data={
            "customer_name": "Ali",
        },
    )

    assert token.customer_name == "Ali"
    assert token.customer_phone is None
    assert token.customer_id is None


def test_create_walk_in_token_rejects_empty_name(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    with pytest.raises(InvalidTokenDataError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "   ",
            },
        )


def test_create_walk_in_token_rejects_missing_name(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    with pytest.raises(InvalidTokenDataError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={},
        )


def test_create_walk_in_token_rejects_customer_id(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    with pytest.raises(InvalidTokenDataError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
                "customer_id": uuid4(),
            },
        )


def test_walk_in_token_does_not_create_customer_record(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customers_before = db.scalar(
        select(func.count()).select_from(Customer)
    )

    token = create_walk_in_token(
        db=db,
        business_id=business.id,
        session_queue_id=session_queue.id,
        token_data={
            "customer_name": "Ali",
            "customer_phone": "03001234567",
        },
    )

    customers_after = db.scalar(
        select(func.count()).select_from(Customer)
    )

    assert token.customer_id is None
    assert customers_after == customers_before


def test_create_walk_in_token_rejects_invalid_phone_type(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    with pytest.raises(InvalidTokenDataError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
                "customer_phone": 123456789,
            },
        )


def test_create_walk_in_token_rejects_long_phone(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    with pytest.raises(InvalidTokenDataError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
                "customer_phone": "1" * 21,
            },
        )


# -------------------------------------------------------------------
# Token numbering tests
# -------------------------------------------------------------------


def test_token_numbers_increment(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    first = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Customer One"},
    )

    second = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Customer Two"},
    )

    third = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Customer Three"},
    )

    assert first.token_number == 1
    assert second.token_number == 2
    assert third.token_number == 3


def test_token_numbering_is_independent_per_queue(db):
    _, business = create_test_business(db)

    _, first_queue = create_active_session_queue(
        db,
        business.id,
    )

    _, second_queue = create_active_session_queue(
        db,
        business.id,
    )

    first_token = create_walk_in_token(
        db,
        business.id,
        first_queue.id,
        {"customer_name": "Customer One"},
    )

    second_token = create_walk_in_token(
        db,
        business.id,
        second_queue.id,
        {"customer_name": "Customer Two"},
    )

    assert first_token.token_number == 1
    assert second_token.token_number == 1


# -------------------------------------------------------------------
# Business isolation tests
# -------------------------------------------------------------------


def test_other_business_cannot_create_token_in_queue(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        first_business.id,
    )

    with pytest.raises(TokenNotFoundError):
        create_walk_in_token(
            db=db,
            business_id=second_business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Unauthorized Customer",
            },
        )


def test_other_business_cannot_list_queue_tokens(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        first_business.id,
    )

    create_walk_in_token(
        db,
        first_business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    with pytest.raises(TokenNotFoundError):
        list_queue_tokens(
            db,
            second_business.id,
            session_queue.id,
        )


def test_other_business_cannot_get_token(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        first_business.id,
    )

    token = create_walk_in_token(
        db,
        first_business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    with pytest.raises(TokenNotFoundError):
        get_queue_token(
            db,
            second_business.id,
            session_queue.id,
            token.id,
        )


def test_other_business_cannot_modify_token(db):
    _, first_business = create_test_business(db)
    _, second_business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        first_business.id,
    )

    token = create_walk_in_token(
        db,
        first_business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    with pytest.raises(TokenNotFoundError):
        cancel_queue_token(
            db,
            second_business.id,
            session_queue.id,
            token.id,
        )

    db.refresh(token)

    assert token.status == "waiting"


def test_token_must_belong_to_requested_session_queue(db):
    _, business = create_test_business(db)

    _, first_queue = create_active_session_queue(
        db,
        business.id,
    )

    _, second_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db,
        business.id,
        first_queue.id,
        {"customer_name": "Ali"},
    )

    with pytest.raises(TokenNotFoundError):
        get_queue_token(
            db,
            business.id,
            second_queue.id,
            token.id,
        )


# -------------------------------------------------------------------
# Queue state validation tests
# -------------------------------------------------------------------


def test_cannot_create_token_in_scheduled_queue(db):
    _, business = create_test_business(db)

    target_date = date.today()

    schedule = create_queue_schedule(
        db=db,
        business_id=business.id,
        schedule_data={
            "name": "Daily Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": target_date,
            "days_of_week": [target_date.weekday()],
            "start_time": time(9, 0),
            "end_time": time(17, 0),
        },
    )

    template = create_queue_template(
        db=db,
        business_id=business.id,
        schedule_id=schedule.id,
        template_data={
            "name": "General Queue",
        },
    )

    queue_session = generate_queue_session(
        db=db,
        business_id=business.id,
        schedule_id=schedule.id,
        session_date=target_date,
    )

    session_queue = db.scalar(
        select(SessionQueue).where(
            SessionQueue.session_id == queue_session.id,
            SessionQueue.queue_template_id == template.id,
        )
    )

    with pytest.raises(TokenStateError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
            },
        )


def test_cannot_create_token_in_paused_queue(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    session_queue.status = "paused"
    db.commit()

    with pytest.raises(TokenStateError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
            },
        )


def test_cannot_create_token_in_paused_session(db):
    _, business = create_test_business(db)

    queue_session, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    queue_session.status = "paused"
    db.commit()

    with pytest.raises(TokenStateError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
            },
        )


def test_cannot_create_token_in_closed_queue(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    session_queue.status = "completed"
    db.commit()

    with pytest.raises(TokenStateError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
            },
        )


def test_cannot_create_token_in_closed_session(db):
    _, business = create_test_business(db)

    queue_session, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    queue_session.status = "completed"
    db.commit()

    with pytest.raises(TokenStateError):
        create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue.id,
            token_data={
                "customer_name": "Ali",
            },
        )


# -------------------------------------------------------------------
# Token retrieval tests
# -------------------------------------------------------------------


def test_list_queue_tokens(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    tokens = create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        3,
    )

    result = list_queue_tokens(
        db,
        business.id,
        session_queue.id,
    )

    assert len(result) == 3
    assert [token.token_number for token in result] == [1, 2, 3]
    assert {token.id for token in result} == {
        token.id for token in tokens
    }


def test_get_queue_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    retrieved = get_queue_token(
        db,
        business.id,
        session_queue.id,
        token.id,
    )

    assert retrieved.id == token.id
    assert retrieved.customer_name == "Ali"


# -------------------------------------------------------------------
# Call Next tests
# -------------------------------------------------------------------


def test_call_next_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    tokens = create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        3,
    )

    serving_token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    assert serving_token.id == tokens[0].id
    assert serving_token.token_number == 1
    assert serving_token.status == "serving"
    assert serving_token.called_at is not None


def test_call_next_token_uses_number_order(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    first, second, third = create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        3,
    )

    # Cancel the first token.
    cancel_queue_token(
        db,
        business.id,
        session_queue.id,
        first.id,
    )

    serving_token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    assert serving_token.id == second.id
    assert serving_token.token_number == 2

    db.refresh(third)

    assert third.status == "waiting"


def test_call_next_rejects_when_token_is_already_serving(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        2,
    )

    first = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    with pytest.raises(TokenStateError):
        call_next_token(
            db,
            business.id,
            session_queue.id,
        )

    db.refresh(first)

    assert first.status == "serving"


def test_call_next_rejects_when_no_waiting_tokens(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    with pytest.raises(TokenNotFoundError):
        call_next_token(
            db,
            business.id,
            session_queue.id,
        )


def test_call_next_rejects_paused_queue(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    session_queue.status = "paused"
    db.commit()

    with pytest.raises(TokenStateError):
        call_next_token(
            db,
            business.id,
            session_queue.id,
        )


# -------------------------------------------------------------------
# Token lifecycle tests
# -------------------------------------------------------------------


def test_complete_serving_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        2,
    )

    token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    completed = complete_queue_token(
        db,
        business.id,
        session_queue.id,
        token.id,
    )

    assert completed.status == "completed"
    assert completed.completed_at is not None


def test_skip_serving_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        2,
    )

    token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    skipped = skip_queue_token(
        db,
        business.id,
        session_queue.id,
        token.id,
    )

    assert skipped.status == "skipped"


def test_cancel_waiting_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    cancelled = cancel_queue_token(
        db,
        business.id,
        session_queue.id,
        token.id,
    )

    assert cancelled.status == "cancelled"


def test_cannot_complete_waiting_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    with pytest.raises(TokenStateError):
        complete_queue_token(
            db,
            business.id,
            session_queue.id,
            token.id,
        )


def test_cannot_skip_waiting_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    with pytest.raises(TokenStateError):
        skip_queue_token(
            db,
            business.id,
            session_queue.id,
            token.id,
        )


def test_cannot_cancel_serving_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    with pytest.raises(TokenStateError):
        cancel_queue_token(
            db,
            business.id,
            session_queue.id,
            token.id,
        )


def test_can_call_next_after_completing_current_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    first, second = create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        2,
    )

    serving = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    complete_queue_token(
        db,
        business.id,
        session_queue.id,
        serving.id,
    )

    next_token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    assert next_token.id == second.id
    assert next_token.token_number == 2

    db.refresh(first)

    assert first.status == "completed"


def test_can_call_next_after_skipping_current_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    first, second = create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        2,
    )

    serving = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    skip_queue_token(
        db,
        business.id,
        session_queue.id,
        serving.id,
    )

    next_token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    assert next_token.id == second.id

    db.refresh(first)

    assert first.status == "skipped"


def test_can_complete_serving_token_while_queue_is_paused(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    session_queue.status = "paused"
    db.commit()

    completed = complete_queue_token(
        db,
        business.id,
        session_queue.id,
        token.id,
    )

    assert completed.status == "completed"


def test_cannot_modify_token_in_closed_queue(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Ali"},
    )

    session_queue.status = "completed"
    db.commit()

    with pytest.raises(TokenStateError):
        cancel_queue_token(
            db,
            business.id,
            session_queue.id,
            token.id,
        )


# -------------------------------------------------------------------
# PostgreSQL concurrency tests
# -------------------------------------------------------------------


def test_concurrent_token_creation_generates_unique_numbers(
    test_session_factory,
):
    with test_session_factory() as db:
        user, business = create_test_business(db)

        business_id = business.id
        user_id = user.id

        _, session_queue = create_active_session_queue(
            db,
            business_id,
        )

        session_queue_id = session_queue.id

        db.commit()

    barrier = Barrier(2)

    def create_token_concurrently(customer_name):
        with test_session_factory() as db:
            barrier.wait()

            token = create_walk_in_token(
                db=db,
                business_id=business_id,
                session_queue_id=session_queue_id,
                token_data={
                    "customer_name": customer_name,
                },
            )

            return token.token_number

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                create_token_concurrently,
                "Customer One",
            )

            second = executor.submit(
                create_token_concurrently,
                "Customer Two",
            )

            token_numbers = sorted([
                first.result(),
                second.result(),
            ])

        assert token_numbers == [1, 2]

        with test_session_factory() as db:
            tokens = db.scalars(
                select(Token).where(
                    Token.business_id == business_id,
                    Token.session_queue_id == session_queue_id,
                )
            ).all()

            assert len(tokens) == 2
            assert sorted(
                token.token_number for token in tokens
            ) == [1, 2]

    finally:
        with test_session_factory() as db:
            db.execute(
                delete(Token).where(
                    Token.business_id == business_id,
                )
            )

            db.execute(
                delete(SessionQueue).where(
                    SessionQueue.business_id == business_id,
                )
            )

            db.execute(
                delete(QueueSession).where(
                    QueueSession.business_id == business_id,
                )
            )

            db.execute(
                delete(QueueTemplate).where(
                    QueueTemplate.business_id == business_id,
                )
            )

            db.execute(
                delete(QueueSchedule).where(
                    QueueSchedule.business_id == business_id,
                )
            )

            db.execute(
                delete(AuditLog).where(
                    AuditLog.business_id == business_id,
                )
            )

            db.execute(
                delete(Business).where(
                    Business.id == business_id,
                )
            )

            db.execute(
                delete(User).where(
                    User.id == user_id,
                )
            )

            db.commit()


def test_concurrent_call_next_allows_only_one_serving_token(
    test_session_factory,
):
    with test_session_factory() as db:
        user, business = create_test_business(db)

        business_id = business.id
        user_id = user.id

        _, session_queue = create_active_session_queue(
            db,
            business_id,
        )

        session_queue_id = session_queue.id

        create_walk_in_tokens(
            db,
            business_id,
            session_queue_id,
            2,
        )

        db.commit()

    barrier = Barrier(2)

    def call_next_concurrently():
        with test_session_factory() as db:
            barrier.wait()

            return call_next_token(
                db,
                business_id,
                session_queue_id,
            )

    successful_calls = []
    rejected_calls = []

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(call_next_concurrently)
                for _ in range(2)
            ]

            for future in futures:
                try:
                    successful_calls.append(future.result())

                except TokenStateError as error:
                    rejected_calls.append(error)

        assert len(successful_calls) == 1
        assert len(rejected_calls) == 1

        with test_session_factory() as db:
            serving_tokens = db.scalars(
                select(Token).where(
                    Token.business_id == business_id,
                    Token.session_queue_id == session_queue_id,
                    Token.status == "serving",
                )
            ).all()

            assert len(serving_tokens) == 1

    finally:
        with test_session_factory() as db:
            db.execute(
                delete(Token).where(
                    Token.business_id == business_id,
                )
            )

            db.execute(
                delete(SessionQueue).where(
                    SessionQueue.business_id == business_id,
                )
            )

            db.execute(
                delete(QueueSession).where(
                    QueueSession.business_id == business_id,
                )
            )

            db.execute(
                delete(QueueTemplate).where(
                    QueueTemplate.business_id == business_id,
                )
            )

            db.execute(
                delete(QueueSchedule).where(
                    QueueSchedule.business_id == business_id,
                )
            )

            db.execute(
                delete(AuditLog).where(
                    AuditLog.business_id == business_id,
                )
            )

            db.execute(
                delete(Business).where(
                    Business.id == business_id,
                )
            )

            db.execute(
                delete(User).where(
                    User.id == user_id,
                )
            )

            db.commit()

# -------------------------------------------------------------------
# Customer live queue tracking tests
# -------------------------------------------------------------------


def test_customer_token_tracking_returns_queue_position(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customer = Customer(
        name="Tracking Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add(customer)
    db.flush()

    first_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "First Customer"},
    )

    customer_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": customer.name},
    )

    customer_token.customer_id = customer.id
    db.commit()

    tracking = get_customer_token_tracking(
        db,
        customer.id,
        customer_token.id,
    )

    assert tracking["token_number"] == 2
    assert tracking["status"] == "waiting"
    assert tracking["people_ahead"] == 1
    assert tracking["currently_serving_token"] is None
    assert tracking["waiting_count"] == 2
    assert tracking["estimated_wait_minutes"] is None

    assert first_token.status == "waiting"


def test_customer_token_tracking_includes_serving_token_in_position(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customer = Customer(
        name="Tracking Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add(customer)
    db.flush()

    first_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "First Customer"},
    )

    customer_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": customer.name},
    )

    customer_token.customer_id = customer.id

    serving_token = call_next_token(
        db,
        business.id,
        session_queue.id,
    )

    tracking = get_customer_token_tracking(
        db,
        customer.id,
        customer_token.id,
    )

    assert serving_token.id == first_token.id
    assert tracking["token_number"] == 2
    assert tracking["status"] == "waiting"
    assert tracking["people_ahead"] == 1
    assert tracking["currently_serving_token"] == 1
    assert tracking["waiting_count"] == 1


def test_customer_token_tracking_calculates_estimated_wait(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customer = Customer(
        name="Tracking Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add(customer)
    db.flush()

    now = datetime.now(timezone.utc)

    # Three completed tokens, each taking two minutes.
    for token_number in range(1, 4):
        token = create_walk_in_token(
            db,
            business.id,
            session_queue.id,
            {"customer_name": f"Completed Customer {token_number}"},
        )

        token.status = "completed"
        token.called_at = now - timedelta(
            minutes=20 - (token_number * 3)
        )
        token.completed_at = token.called_at + timedelta(minutes=2)

    serving_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": "Serving Customer"},
    )

    serving_token.status = "serving"
    serving_token.called_at = now - timedelta(minutes=1)

    customer_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": customer.name},
    )

    customer_token.customer_id = customer.id

    db.commit()

    tracking = get_customer_token_tracking(
        db,
        customer.id,
        customer_token.id,
    )

    assert tracking["status"] == "waiting"
    assert tracking["people_ahead"] == 1
    assert tracking["currently_serving_token"] == 4
    assert tracking["waiting_count"] == 1
    assert tracking["estimated_wait_minutes"] == 1


def test_customer_token_tracking_returns_zero_for_serving_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customer = Customer(
        name="Serving Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add(customer)
    db.flush()

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": customer.name},
    )

    token.customer_id = customer.id
    token.status = "serving"
    token.called_at = datetime.now(timezone.utc)

    db.commit()

    tracking = get_customer_token_tracking(
        db,
        customer.id,
        token.id,
    )

    assert tracking["status"] == "serving"
    assert tracking["people_ahead"] == 0
    assert tracking["currently_serving_token"] == token.token_number
    assert tracking["estimated_wait_minutes"] == 0


def test_customer_cannot_track_another_customers_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    first_customer = Customer(
        name="First Customer",
        email=f"{uuid4()}@example.com",
    )

    second_customer = Customer(
        name="Second Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add_all([first_customer, second_customer])
    db.flush()

    token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": first_customer.name},
    )

    token.customer_id = first_customer.id
    db.commit()

    with pytest.raises(TokenNotFoundError):
        get_customer_token_tracking(
            db,
            second_customer.id,
            token.id,
        )


def test_customer_cannot_track_walk_in_token(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customer = Customer(
        name="Tracking Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add(customer)
    db.flush()

    walk_in_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {
            "customer_name": "Walk In Customer",
            "customer_phone": "03001234567",
        },
    )

    with pytest.raises(TokenNotFoundError):
        get_customer_token_tracking(
            db,
            customer.id,
            walk_in_token.id,
        )

def test_customer_token_tracking_calculates_wait_for_multiple_people_ahead(db):
    _, business = create_test_business(db)

    _, session_queue = create_active_session_queue(
        db,
        business.id,
    )

    customer = Customer(
        name="Tracking Customer",
        email=f"{uuid4()}@example.com",
    )

    db.add(customer)
    db.flush()

    now = datetime.now(timezone.utc)

    # Three completed tokens, each taking two minutes.
    for token_number in range(1, 4):
        token = create_walk_in_token(
            db,
            business.id,
            session_queue.id,
            {"customer_name": f"Completed Customer {token_number}"},
        )

        token.status = "completed"
        token.called_at = now - timedelta(minutes=20)
        token.completed_at = token.called_at + timedelta(minutes=2)

    # Two waiting tokens ahead of the customer.
    create_walk_in_tokens(
        db,
        business.id,
        session_queue.id,
        2,
    )

    customer_token = create_walk_in_token(
        db,
        business.id,
        session_queue.id,
        {"customer_name": customer.name},
    )

    customer_token.customer_id = customer.id

    db.commit()

    tracking = get_customer_token_tracking(
        db,
        customer.id,
        customer_token.id,
    )

    assert tracking["status"] == "waiting"
    assert tracking["people_ahead"] == 2
    assert tracking["currently_serving_token"] is None
    assert tracking["estimated_wait_minutes"] == 4

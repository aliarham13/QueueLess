from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.business import Business
from app.db.models.customer import Customer
from app.db.models.queue import (
    QueueSchedule,
    QueueSession,
    QueueTemplate,
    SessionQueue,
)
from app.db.models.token import Token
from app.services.realtime import publish_queue_event
from math import ceil
class TokenNotFoundError(Exception):
    pass


class TokenConflictError(Exception):
    pass


class InvalidTokenDataError(ValueError):
    pass


class TokenStateError(Exception):
    pass


TERMINAL_QUEUE_STATUSES = {
    "completed",
    "ended",
    "cancelled",
}

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_session_queue(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    lock: bool = False,
) -> SessionQueue:

    query = select(SessionQueue).where(
        SessionQueue.id == session_queue_id,
        SessionQueue.business_id == business_id,
    )

    if lock:
        query = query.with_for_update()

    session_queue = db.scalar(query)

    if session_queue is None:
        raise TokenNotFoundError("Session queue not found.")

    return session_queue


def _get_queue_session(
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
        raise TokenNotFoundError("Queue session not found.")

    return queue_session


def _validate_token_creation(
    db: Session,
    business_id: UUID,
    session_queue: SessionQueue,
) -> None:

    queue_session = _get_queue_session(
        db,
        business_id,
        session_queue.session_id,
    )

    if queue_session.status != "active":
        raise TokenStateError(
            "Tokens can only be created for an active queue session."
        )

    if session_queue.status != "active":
        raise TokenStateError(
            "Tokens can only be created for an active queue."
        )


def _validate_token_operations(
    db: Session,
    business_id: UUID,
    session_queue: SessionQueue,
) -> None:

    queue_session = _get_queue_session(
        db,
        business_id,
        session_queue.session_id,
    )

    if session_queue.status in TERMINAL_QUEUE_STATUSES:
        raise TokenStateError(
            "Tokens cannot be modified in a closed queue."
        )

    if queue_session.status in TERMINAL_QUEUE_STATUSES:
        raise TokenStateError(
            "Tokens cannot be modified in a closed queue session."
        )


def _get_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    token_id: UUID,
    lock: bool = False,
) -> Token:

    query = select(Token).where(
        Token.id == token_id,
        Token.business_id == business_id,
        Token.session_queue_id == session_queue_id,
    )

    if lock:
        query = query.with_for_update()

    token = db.scalar(query)

    if token is None:
        raise TokenNotFoundError("Token not found.")

    return token

def _commit_token(
    db: Session,
    token: Token,
) -> Token:

    try:
        session_queue = db.get(
            SessionQueue,
            token.session_queue_id,
        )

        if session_queue is not None:
            publish_queue_event(
                db=db,
                event=f"token.{token.status}",
                business_id=token.business_id,
                session_queue_id=session_queue.id,
                template_id=session_queue.queue_template_id,
                token_id=token.id,
                customer_id=token.customer_id,
            )

        db.commit()
        db.refresh(token)

        return token

    except IntegrityError as error:
        db.rollback()

        raise TokenConflictError(
            "The token operation conflicts with another database operation."
        ) from error

    except Exception:
        db.rollback()
        raise


def create_walk_in_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    token_data: dict,
) -> Token:

    allowed_fields = {
        "customer_name",
        "customer_phone",
    }

    if not isinstance(token_data, dict) or not set(token_data).issubset(
        allowed_fields
    ):
        raise InvalidTokenDataError(
            "Invalid walk-in token data."
        )

    customer_name = token_data.get("customer_name")

    if not isinstance(customer_name, str) or not customer_name.strip():
        raise InvalidTokenDataError(
            "Customer name cannot be empty."
        )

    customer_name = customer_name.strip()

    if len(customer_name) > 150:
        raise InvalidTokenDataError(
            "Customer name cannot exceed 150 characters."
        )

    customer_phone = token_data.get("customer_phone")

    if customer_phone is not None:
        if not isinstance(customer_phone, str):
            raise InvalidTokenDataError(
                "Customer phone must be a string."
            )

        customer_phone = customer_phone.strip() or None

        if customer_phone is not None and len(customer_phone) > 20:
            raise InvalidTokenDataError(
                "Customer phone cannot exceed 20 characters."
            )

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
        lock=True,
    )

    _validate_token_creation(
        db,
        business_id,
        session_queue,
    )

    last_token_number = db.scalar(
        select(func.max(Token.token_number)).where(
            Token.business_id == business_id,
            Token.session_queue_id == session_queue_id,
        )
    )

    token = Token(
        business_id=business_id,
        session_queue_id=session_queue_id,
        customer_id=None,
        token_number=(last_token_number or 0) + 1,
        customer_name=customer_name,
        customer_phone=customer_phone,
        status="waiting",
    )

    db.add(token)

    return _commit_token(db, token)

def create_customer_token(
    db: Session,
    template_id: UUID,
    customer: Customer,
) -> Token:
    """
    Create a token for an authenticated customer using a public
    queue template link.

    The active SessionQueue is resolved internally. Customers never
    submit a session_queue_id or customer_id.
    """

    template = db.scalar(
        select(QueueTemplate).where(
            QueueTemplate.id == template_id,
            QueueTemplate.is_active.is_(True),
            QueueTemplate.revoked_at.is_(None),
        )
    )

    if template is None:
        raise TokenNotFoundError("Public queue not found.")

    customer_name = customer.name

    if (
        not isinstance(customer_name, str)
        or not customer_name.strip()
        or len(customer_name.strip()) > 150
    ):
        raise InvalidTokenDataError(
            "Customer name must contain between 1 and 150 characters."
        )

    now = _now()

    # Resolve and lock the currently active session queue.
    # This serializes token creation for both walk-in and registered
    # customers, preventing duplicate token numbers.
    session_queue = db.scalar(
        select(SessionQueue)
        .join(
            QueueSession,
            SessionQueue.session_id == QueueSession.id,
        )
        .join(
            QueueSchedule,
            QueueSession.schedule_id == QueueSchedule.id,
        )
        .join(
            Business,
            SessionQueue.business_id == Business.id,
        )
        .where(
            SessionQueue.queue_template_id == template.id,
            SessionQueue.business_id == template.business_id,
            SessionQueue.status == "active",
            SessionQueue.starts_at <= now,
            SessionQueue.ends_at > now,
            QueueSession.status == "active",
            QueueSession.starts_at <= now,
            QueueSession.ends_at > now,
            QueueSchedule.is_active.is_(True),
            QueueSchedule.revoked_at.is_(None),
            Business.is_active.is_(True),
        )
        .with_for_update(of=SessionQueue)
    )

    if session_queue is None:
        raise TokenStateError(
            "This queue is not currently accepting customers."
        )

    # Do not allow the same customer to hold multiple active
    # tokens in the same session queue.
    existing_token = db.scalar(
        select(Token.id).where(
            Token.business_id == session_queue.business_id,
            Token.session_queue_id == session_queue.id,
            Token.customer_id == customer.id,
            Token.status.in_(["waiting", "serving"]),
        )
    )

    if existing_token is not None:
        raise TokenConflictError(
            "You already have an active token in this queue."
        )

    last_token_number = db.scalar(
        select(func.max(Token.token_number)).where(
            Token.business_id == session_queue.business_id,
            Token.session_queue_id == session_queue.id,
        )
    )

    token = Token(
        business_id=session_queue.business_id,
        session_queue_id=session_queue.id,
        customer_id=customer.id,
        token_number=(last_token_number or 0) + 1,
        customer_name=customer_name.strip(),
        customer_phone=None,
        status="waiting",
    )

    db.add(token)

    return _commit_token(db, token)



def list_customer_tokens(
    db: Session,
    customer_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> list[Token]:

    return db.scalars(
        select(Token)
        .where(
            Token.customer_id == customer_id,
        )
        .order_by(
            Token.created_at.desc(),
            Token.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()


def get_customer_token(
    db: Session,
    customer_id: UUID,
    token_id: UUID,
) -> Token:

    token = db.scalar(
        select(Token).where(
            Token.id == token_id,
            Token.customer_id == customer_id,
        )
    )

    if token is None:
        raise TokenNotFoundError("Token not found.")

    return token


def cancel_customer_token(
    db: Session,
    customer_id: UUID,
    token_id: UUID,
) -> Token:

    # First resolve the token's queue without locking the token.
    # This allows us to follow the same lock order as business
    # token operations: SessionQueue first, then Token.
    token_reference = db.execute(
        select(
            Token.business_id,
            Token.session_queue_id,
        ).where(
            Token.id == token_id,
            Token.customer_id == customer_id,
        )
    ).first()

    if token_reference is None:
        raise TokenNotFoundError("Token not found.")

    business_id, session_queue_id = token_reference

    # Lock the queue first to serialize this operation with
    # call-next and other token lifecycle operations.
    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
        lock=True,
    )

    _validate_token_operations(
        db,
        business_id,
        session_queue,
    )

    # Recheck ownership while retrieving the locked token.
    token = db.scalar(
        select(Token)
        .where(
            Token.id == token_id,
            Token.customer_id == customer_id,
            Token.business_id == business_id,
            Token.session_queue_id == session_queue_id,
        )
        .with_for_update()
    )

    if token is None:
        raise TokenNotFoundError("Token not found.")

    if token.status != "waiting":
        raise TokenStateError(
            "Only a waiting token can be cancelled."
        )

    token.status = "cancelled"

    return _commit_token(db, token)


def list_queue_tokens(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> list[Token]:

    _get_session_queue(
        db,
        business_id,
        session_queue_id,
    )

    return db.scalars(
        select(Token)
        .where(
            Token.business_id == business_id,
            Token.session_queue_id == session_queue_id,
        )
        .order_by(Token.token_number.asc())
    ).all()


def get_queue_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    token_id: UUID,
) -> Token:

    _get_session_queue(
        db,
        business_id,
        session_queue_id,
    )

    return _get_token(
        db,
        business_id,
        session_queue_id,
        token_id,
    )


def call_next_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
) -> Token:

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
        lock=True,
    )

    _validate_token_creation(
        db,
        business_id,
        session_queue,
    )

    current_serving_token = db.scalar(
        select(Token)
        .where(
            Token.business_id == business_id,
            Token.session_queue_id == session_queue_id,
            Token.status == "serving",
        )
        .with_for_update()
    )

    if current_serving_token is not None:
        raise TokenStateError(
            "Complete, skip, or cancel the currently serving token before calling the next token."
        )

    next_token = db.scalar(
        select(Token)
        .where(
            Token.business_id == business_id,
            Token.session_queue_id == session_queue_id,
            Token.status == "waiting",
        )
        .order_by(Token.token_number.asc())
        .limit(1)
        .with_for_update()
    )

    if next_token is None:
        raise TokenNotFoundError(
            "There are no waiting tokens in this queue."
        )

    next_token.status = "serving"
    next_token.called_at = _now()

    return _commit_token(db, next_token)


def complete_queue_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    token_id: UUID,
) -> Token:

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
        lock=True,
    )

    _validate_token_operations(
        db,
        business_id,
        session_queue,
    )

    token = _get_token(
        db,
        business_id,
        session_queue_id,
        token_id,
        lock=True,
    )

    if token.status != "serving":
        raise TokenStateError(
            "Only a serving token can be completed."
        )

    token.status = "completed"
    token.completed_at = _now()

    return _commit_token(db, token)


def skip_queue_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    token_id: UUID,
) -> Token:

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
        lock=True,
    )

    _validate_token_operations(
        db,
        business_id,
        session_queue,
    )

    token = _get_token(
        db,
        business_id,
        session_queue_id,
        token_id,
        lock=True,
    )

    if token.status != "serving":
        raise TokenStateError(
            "Only a serving token can be skipped."
        )

    token.status = "skipped"

    return _commit_token(db, token)


def cancel_queue_token(
    db: Session,
    business_id: UUID,
    session_queue_id: UUID,
    token_id: UUID,
) -> Token:

    session_queue = _get_session_queue(
        db,
        business_id,
        session_queue_id,
        lock=True,
    )

    _validate_token_operations(
        db,
        business_id,
        session_queue,
    )

    token = _get_token(
        db,
        business_id,
        session_queue_id,
        token_id,
        lock=True,
    )

    if token.status != "waiting":
        raise TokenStateError(
            "Only a waiting token can be cancelled."
        )

    token.status = "cancelled"

    return _commit_token(db, token)


def get_customer_token_tracking(
    db: Session,
    customer_id: UUID,
    token_id: UUID,
) -> dict:
    token = db.scalar(
        select(Token).where(
            Token.id == token_id,
            Token.customer_id == customer_id,
        )
    )

    if token is None:
        raise TokenNotFoundError("Token not found.")

    session_queue_id = token.session_queue_id

    waiting_count = db.scalar(
        select(func.count(Token.id)).where(
            Token.session_queue_id == session_queue_id,
            Token.status == "waiting",
        )
    ) or 0

    serving_token = db.scalar(
        select(Token).where(
            Token.session_queue_id == session_queue_id,
            Token.status == "serving",
        )
    )

    currently_serving_token = (
        serving_token.token_number
        if serving_token is not None
        else None
    )

    waiting_ahead_count = 0

    if token.status == "waiting":
        waiting_ahead_count = db.scalar(
            select(func.count(Token.id)).where(
                Token.session_queue_id == session_queue_id,
                Token.status == "waiting",
                Token.token_number < token.token_number,
            )
        ) or 0

    people_ahead = waiting_ahead_count

    if token.status == "waiting" and serving_token is not None:
        people_ahead += 1

    estimated_wait_minutes = None

    if token.status == "serving":
        estimated_wait_minutes = 0

    elif (
        token.status == "waiting"
        and waiting_ahead_count == 0
        and serving_token is None
    ):
        estimated_wait_minutes = 0

    elif token.status == "waiting":
        average_duration_query = db.execute(
            select(
                func.count(Token.id),
                func.avg(
                    func.extract(
                        "epoch",
                        Token.completed_at - Token.called_at,
                    )
                ),
            ).where(
                Token.session_queue_id == session_queue_id,
                Token.status == "completed",
                Token.called_at.is_not(None),
                Token.completed_at.is_not(None),
                Token.completed_at > Token.called_at,
            )
        )

        completed_count, average_duration_seconds = (
            average_duration_query.one()
        )

        if completed_count >= 3 and average_duration_seconds is not None:
            average_duration_seconds = float(
                average_duration_seconds
            )

            estimated_wait_seconds = (
                waiting_ahead_count * average_duration_seconds
            )

            if serving_token is not None:
                elapsed_seconds = 0

                if serving_token.called_at is not None:
                    elapsed_seconds = max(
                        (_now() - serving_token.called_at).total_seconds(),
                        0,
                    )

                remaining_serving_seconds = max(
                    average_duration_seconds - elapsed_seconds,
                    0,
                )

                estimated_wait_seconds += remaining_serving_seconds

            estimated_wait_minutes = ceil(
                estimated_wait_seconds / 60
            )

    return {
        "token_number": token.token_number,
        "status": token.status,
        "people_ahead": people_ahead,
        "currently_serving_token": currently_serving_token,
        "waiting_count": waiting_count,
        "estimated_wait_minutes": estimated_wait_minutes,
    }

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.queue import QueueSession, SessionQueue
from app.db.models.token import Token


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

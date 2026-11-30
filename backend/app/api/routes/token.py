
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_business
from app.db.database import get_db
from app.db.models.business import Business
from app.schemas.token import (
    TokenResponse,
    WalkInTokenCreateRequest,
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
)


router = APIRouter()


def _handle_token_error(error: Exception) -> None:
    if isinstance(error, TokenNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    if isinstance(error, InvalidTokenDataError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    if isinstance(error, (TokenConflictError, TokenStateError)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    raise error


# -------------------------------------------------------------------
# Token creation and retrieval
# -------------------------------------------------------------------


@router.post(
    "/session-queues/{session_queue_id}/tokens",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_walk_in_token_endpoint(
    session_queue_id: UUID,
    token_data: WalkInTokenCreateRequest,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return create_walk_in_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            token_data=token_data.model_dump(),
        )

    except (
        TokenNotFoundError,
        InvalidTokenDataError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)


@router.get(
    "/session-queues/{session_queue_id}/tokens",
    response_model=list[TokenResponse],
)
def list_queue_tokens_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return list_queue_tokens(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except TokenNotFoundError as error:
        _handle_token_error(error)


@router.get(
    "/session-queues/{session_queue_id}/tokens/{token_id}",
    response_model=TokenResponse,
)
def get_queue_token_endpoint(
    session_queue_id: UUID,
    token_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return get_queue_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            token_id=token_id,
        )

    except TokenNotFoundError as error:
        _handle_token_error(error)


# -------------------------------------------------------------------
# Call next token
# -------------------------------------------------------------------


@router.post(
    "/session-queues/{session_queue_id}/call-next",
    response_model=TokenResponse,
)
def call_next_token_endpoint(
    session_queue_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return call_next_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
        )

    except (
        TokenNotFoundError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)


# -------------------------------------------------------------------
# Token lifecycle
# -------------------------------------------------------------------


@router.post(
    "/session-queues/{session_queue_id}/tokens/{token_id}/complete",
    response_model=TokenResponse,
)
def complete_queue_token_endpoint(
    session_queue_id: UUID,
    token_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return complete_queue_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            token_id=token_id,
        )

    except (
        TokenNotFoundError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)


@router.post(
    "/session-queues/{session_queue_id}/tokens/{token_id}/skip",
    response_model=TokenResponse,
)
def skip_queue_token_endpoint(
    session_queue_id: UUID,
    token_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return skip_queue_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            token_id=token_id,
        )

    except (
        TokenNotFoundError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)


@router.post(
    "/session-queues/{session_queue_id}/tokens/{token_id}/cancel",
    response_model=TokenResponse,
)
def cancel_queue_token_endpoint(
    session_queue_id: UUID,
    token_id: UUID,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db),
):
    try:
        return cancel_queue_token(
            db=db,
            business_id=business.id,
            session_queue_id=session_queue_id,
            token_id=token_id,
        )

    except (
        TokenNotFoundError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)

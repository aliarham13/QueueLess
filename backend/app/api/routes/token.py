from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_current_business,
    get_current_customer,
)
from app.schemas.token import CustomerTokenTrackingResponse
from app.services.token import get_customer_token_tracking
from app.db.database import get_db
from app.db.models.business import Business
from app.db.models.customer import Customer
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
    create_customer_token,
    create_walk_in_token,
    get_queue_token,
    list_queue_tokens,
    skip_queue_token,
    cancel_customer_token,
    get_customer_token,
    list_customer_tokens,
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
# Customer self-service queue joining
# -------------------------------------------------------------------


@router.post(
    "/public/{template_id}/join",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def join_public_queue_endpoint(
    template_id: UUID,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    try:
        return create_customer_token(
            db=db,
            template_id=template_id,
            customer=customer,
        )

    except (
        TokenNotFoundError,
        InvalidTokenDataError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)




# -------------------------------------------------------------------
# Customer ticket management
# -------------------------------------------------------------------


@router.get(
    "/customer/tokens",
    response_model=list[TokenResponse],
)
def list_customer_tokens_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    return list_customer_tokens(
        db=db,
        customer_id=customer.id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/customer/tokens/{token_id}",
    response_model=TokenResponse,
)
def get_customer_token_endpoint(
    token_id: UUID,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    try:
        return get_customer_token(
            db=db,
            customer_id=customer.id,
            token_id=token_id,
        )

    except TokenNotFoundError as error:
        _handle_token_error(error)


@router.post(
    "/customer/tokens/{token_id}/cancel",
    response_model=TokenResponse,
)
def cancel_customer_token_endpoint(
    token_id: UUID,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
):
    try:
        return cancel_customer_token(
            db=db,
            customer_id=customer.id,
            token_id=token_id,
        )

    except (
        TokenNotFoundError,
        TokenConflictError,
        TokenStateError,
    ) as error:
        _handle_token_error(error)

# -------------------------------------------------------------------
# Business token creation and retrieval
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

@router.get(
    "/customer/tokens/{token_id}/tracking",
    response_model=CustomerTokenTrackingResponse,
)
def get_customer_token_tracking_endpoint(
    token_id: UUID,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer),
):
    try:
        return get_customer_token_tracking(
            db=db,
            customer_id=current_customer.id,
            token_id=token_id,
        )

    except TokenNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error
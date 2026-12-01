import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.customer import (
    CustomerEmailVerificationRequest,
    CustomerEmailVerificationConfirm,
    CustomerAuthResponse,
    CustomerMessageResponse,
    CustomerResponse,
)
from app.services.customer_auth import (
    CustomerVerificationResendCooldownError,
    CustomerVerificationRateLimitError,
    InvalidCustomerVerificationTokenError,
    InvalidCustomerRefreshTokenError,
    CustomerRefreshTokenReuseDetectedError,
    request_customer_email_verification,
    invalidate_customer_email_verification,
    verify_customer_email,
    refresh_customer_access_token,
    logout_customer_session,
    logout_all_customer_sessions,
)
from app.services.email import (
    EmailConfigurationError,
    EmailDeliveryError,
    send_verification_email,
)
from app.api.dependencies import (
    get_current_customer,
    get_current_customer_token_payload,
    require_csrf_protection,
)
from settings import settings


router = APIRouter()

logger = logging.getLogger(__name__)


def _send_customer_verification_email(
    recipient_email: str,
    verification_token: str,
) -> None:

    verification_url = (
        f"{settings.frontend_url.rstrip('/')}"
        f"/customer/verify?token={verification_token}"
    )

    send_verification_email(
        recipient_email=recipient_email,
        verification_url=verification_url,
    )


def _set_customer_refresh_cookie(
    response: Response,
    refresh_token: str,
) -> None:

    response.set_cookie(
        key="queueless_customer_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.environment.lower() == "production",
        samesite="lax",
        path=f"{settings.api_prefix}/customers/auth",
        max_age=(
            settings.customer_refresh_token_expire_days
            * 24
            * 60
            * 60
        ),
    )


def _delete_customer_refresh_cookie(
    response: Response,
) -> None:

    response.delete_cookie(
        key="queueless_customer_refresh_token",
        path=f"{settings.api_prefix}/customers/auth",
        secure=settings.environment.lower() == "production",
        httponly=True,
        samesite="lax",
    )


def _customer_auth_response(
    customer,
    access_token: str,
) -> CustomerAuthResponse:

    return CustomerAuthResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        customer=CustomerResponse(
            id=customer.id,
            name=customer.name,
            email=customer.email,
            created_at=customer.created_at,
        ),
    )


@router.post(
    "/email/request",
    response_model=CustomerMessageResponse,
)
def request_email_verification(
    data: CustomerEmailVerificationRequest,
    db: Session = Depends(get_db),
) -> CustomerMessageResponse:

    generic_message = (
        "If this email address is eligible, "
        "a verification link will be sent shortly."
    )

    try:
        result = request_customer_email_verification(
            db=db,
            name=data.name,
            email=str(data.email),
        )

    except (
        CustomerVerificationResendCooldownError,
        CustomerVerificationRateLimitError,
    ):
        return CustomerMessageResponse(
            message=generic_message,
        )

    if result is None:
        return CustomerMessageResponse(
            message=generic_message,
        )

    recipient_email, verification_token = result

    try:
        _send_customer_verification_email(
            recipient_email=recipient_email,
            verification_token=verification_token,
        )

    except (EmailConfigurationError, EmailDeliveryError):
        # Invalidate a token that could not be delivered.
        try:
            invalidate_customer_email_verification(
                db=db,
                email=recipient_email,
                token=verification_token,
            )
        except Exception:
            logger.exception(
                "Failed to invalidate an undelivered customer "
                "verification token."
            )

        # Keep the response generic to avoid revealing
        # whether an email address belongs to a customer.
        logger.exception(
            "Customer verification email delivery failed."
        )

    return CustomerMessageResponse(
        message=generic_message,
    )


@router.post(
    "/email/verify",
    response_model=CustomerAuthResponse,
)
def verify_customer_email_endpoint(
    data: CustomerEmailVerificationConfirm,
    response: Response,
    db: Session = Depends(get_db),
) -> CustomerAuthResponse:

    try:
        customer, access_token, refresh_token = (
            verify_customer_email(
                db=db,
                token=data.token,
            )
        )

    except InvalidCustomerVerificationTokenError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "The verification link is invalid or has expired."
            ),
        ) from error

    _set_customer_refresh_cookie(
        response=response,
        refresh_token=refresh_token,
    )

    return _customer_auth_response(
        customer=customer,
        access_token=access_token,
    )


@router.post(
    "/refresh",
    response_model=CustomerAuthResponse,
    dependencies=[Depends(require_csrf_protection)],
)
def refresh_customer_session(
    response: Response,
    refresh_token: str | None = Cookie(
        default=None,
        alias="queueless_customer_refresh_token",
    ),
    db: Session = Depends(get_db),
) -> CustomerAuthResponse:

    if not refresh_token:
        _delete_customer_refresh_cookie(response)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is missing.",
        )

    try:
        customer, access_token, new_refresh_token = (
            refresh_customer_access_token(
                db=db,
                raw_refresh_token=refresh_token,
            )
        )

    except (
        InvalidCustomerRefreshTokenError,
        CustomerRefreshTokenReuseDetectedError,
    ) as error:

        _delete_customer_refresh_cookie(response)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Refresh token is invalid or expired. "
                "Please verify your email again."
            ),
            headers=dict(response.headers),
        ) from error

    _set_customer_refresh_cookie(
        response=response,
        refresh_token=new_refresh_token,
    )

    return _customer_auth_response(
        customer=customer,
        access_token=access_token,
    )


@router.get(
    "/me",
    response_model=CustomerResponse,
)
def get_current_customer_details(
    current_customer=Depends(get_current_customer),
) -> CustomerResponse:

    return CustomerResponse(
        id=current_customer.id,
        name=current_customer.name,
        email=current_customer.email,
        created_at=current_customer.created_at,
    )


@router.post(
    "/logout",
    response_model=CustomerMessageResponse,
)
def logout_customer(
    response: Response,
    current_customer=Depends(get_current_customer),
    payload: dict = Depends(get_current_customer_token_payload),
    db: Session = Depends(get_db),
) -> CustomerMessageResponse:

    logout_customer_session(
        db=db,
        customer_id=current_customer.id,
        family_id=UUID(payload["family_id"]),
    )

    _delete_customer_refresh_cookie(response)

    return CustomerMessageResponse(
        message="You have been logged out successfully.",
    )


@router.post(
    "/logout-all",
    response_model=CustomerMessageResponse,
)
def logout_all_customer_devices(
    response: Response,
    current_customer=Depends(get_current_customer),
    db: Session = Depends(get_db),
) -> CustomerMessageResponse:

    logout_all_customer_sessions(
        db=db,
        customer_id=current_customer.id,
    )

    _delete_customer_refresh_cookie(response)

    return CustomerMessageResponse(
        message="You have been logged out from all devices.",
    )
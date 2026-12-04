from datetime import datetime, timezone
from uuid import UUID
import logging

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

from app.schemas.auth import (
    RegisterRequest,
    RegisterResponse,
    VerifyEmailRequest,
    ResendVerificationRequest,
    MessageResponse,
    LoginRequest,
    LoginResponse,
    AuthenticatedUserResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)

from app.services.auth import (
    EmailAlreadyRegisteredError,
    InvalidFullNameError,
    InvalidVerificationTokenError,
    VerificationResendCooldownError,
    register_user,
    verify_email,
    resend_verification_token,
    InvalidCredentialsError,
    EmailNotVerifiedError,
    InactiveUserError,
    login_user,
    InvalidRefreshTokenError,
    RefreshTokenReuseDetectedError,
    refresh_access_token,
    logout_user,
    logout_all_user_sessions,
    InvalidPasswordResetTokenError,
    request_password_reset,
    reset_user_password,
)

from app.services.password import PasswordPolicyError

from app.services.email import (
    EmailConfigurationError,
    EmailDeliveryError,
    send_verification_email,
    send_password_reset_email,
)

from settings import settings

from app.api.dependencies import (
    get_current_user,
    get_current_token_payload,
    require_csrf_protection,
)


router = APIRouter()

logger = logging.getLogger(__name__)


def _send_verification_email(
    recipient_email: str,
    verification_token: str,
) -> None:

    verification_url = (
        f"{settings.frontend_url.rstrip('/')}"
        f"/verify?token={verification_token}"
    )

    send_verification_email(
        recipient_email=recipient_email,
        verification_url=verification_url,
    )


def _send_password_reset_email(
    recipient_email: str,
    reset_token: str,
) -> None:

    reset_url = (
        f"{settings.frontend_url.rstrip('/')}"
        f"/reset-password?token={reset_token}"
    )

    send_password_reset_email(
        recipient_email=recipient_email,
        reset_url=reset_url,
    )


def _set_refresh_cookie(
    response: Response,
    refresh_token: str,
) -> None:

    response.set_cookie(
        key="queueless_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.environment.lower() == "production",
        samesite="lax",
        path=f"{settings.api_prefix}/auth",
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
    )


def _delete_refresh_cookie(
    response: Response,
) -> None:

    response.delete_cookie(
        key="queueless_refresh_token",
        path=f"{settings.api_prefix}/auth",
        secure=settings.environment.lower() == "production",
        httponly=True,
        samesite="lax",
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
) -> RegisterResponse:

    try:
        user, verification_token = register_user(
            db=db,
            full_name=data.full_name,
            email=str(data.email),
            password=data.password,
        )

    except InvalidFullNameError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    except PasswordPolicyError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    except EmailAlreadyRegisteredError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    try:
        _send_verification_email(
            recipient_email=user.email,
            verification_token=verification_token,
        )

    except (EmailConfigurationError, EmailDeliveryError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Your account was created, but we couldn't send "
                "the verification email. Please request another "
                "verification email."
            ),
        ) from error

    return RegisterResponse(
        message=(
            "Account created successfully. "
            "Please check your email to verify your account."
        )
    )


@router.post(
    "/verify-email",
    response_model=MessageResponse,
)
def verify_email_endpoint(
    data: VerifyEmailRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:

    try:
        verify_email(
            db=db,
            token=data.token,
        )

    except InvalidVerificationTokenError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error

    return MessageResponse(
        message=(
            "Email address verified successfully. "
            "You can now log in."
        )
    )


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
)
def resend_verification_email(
    data: ResendVerificationRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:

    generic_message = (
        "If an account exists and is not verified, "
        "a verification email will be sent shortly."
    )

    try:
        result = resend_verification_token(
            db=db,
            email=str(data.email),
        )

    except VerificationResendCooldownError:
        return MessageResponse(message=generic_message)

    if result is None:
        return MessageResponse(message=generic_message)

    user, verification_token = result

    try:
        _send_verification_email(
            recipient_email=user.email,
            verification_token=verification_token,
        )

    except (EmailConfigurationError, EmailDeliveryError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Unable to send the verification email. "
                "Please try again later."
            ),
        ) from error

    return MessageResponse(message=generic_message)


@router.post(
    "/login",
    response_model=LoginResponse,
    dependencies=[Depends(require_csrf_protection)],
)
def login(
    data: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:

    try:
        user, access_token, refresh_token = login_user(
            db=db,
            email=str(data.email),
            password=data.password,
        )

    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from error

    except EmailNotVerifiedError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in.",
        ) from error

    except InactiveUserError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        ) from error

    _set_refresh_cookie(
        response=response,
        refresh_token=refresh_token,
    )

    return LoginResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=AuthenticatedUserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            is_email_verified=user.is_email_verified,
        ),
    )


@router.post(
    "/refresh",
    response_model=LoginResponse,
    dependencies=[Depends(require_csrf_protection)],
)
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(
        default=None,
        alias="queueless_refresh_token",
    ),
    db: Session = Depends(get_db),
) -> LoginResponse:

    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is missing.",
        )

    try:
        user, access_token, new_refresh_token = (
            refresh_access_token(
                db=db,
                raw_refresh_token=refresh_token,
            )
        )

    except (
        InvalidRefreshTokenError,
        RefreshTokenReuseDetectedError,
    ) as error:

        _delete_refresh_cookie(response)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Refresh token is invalid or expired. "
                "Please log in again."
            ),
            headers=dict(response.headers),
        ) from error

    _set_refresh_cookie(
        response=response,
        refresh_token=new_refresh_token,
    )

    return LoginResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=AuthenticatedUserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            is_email_verified=user.is_email_verified,
        ),
    )


@router.get(
    "/me",
    response_model=AuthenticatedUserResponse,
)
def get_me(
    current_user=Depends(get_current_user),
) -> AuthenticatedUserResponse:

    return AuthenticatedUserResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        is_email_verified=current_user.is_email_verified,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
)
def logout(
    response: Response,
    current_user=Depends(get_current_user),
    payload: dict = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
) -> MessageResponse:

    logout_user(
        db=db,
        user_id=current_user.id,
        token_id=UUID(payload["jti"]),
        family_id=UUID(payload["family_id"]),
        expires_at=datetime.fromtimestamp(
            payload["exp"],
            tz=timezone.utc,
        ),
    )

    _delete_refresh_cookie(response)

    return MessageResponse(
        message="You have been logged out successfully."
    )


@router.post(
    "/logout-all",
    response_model=MessageResponse,
)
def logout_all(
    response: Response,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:

    logout_all_user_sessions(
        db=db,
        user_id=current_user.id,
    )

    _delete_refresh_cookie(response)

    return MessageResponse(
        message="You have been logged out from all devices."
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
)
def forgot_password(
    data: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:

    generic_message = (
        "If an active, verified account exists for that email, "
        "a password reset link will be sent shortly."
    )

    result = request_password_reset(
        db=db,
        email=str(data.email),
    )

    if result is None:
        return MessageResponse(message=generic_message)

    user, reset_token = result

    try:
        _send_password_reset_email(
            recipient_email=user.email,
            reset_token=reset_token,
        )

    except (EmailConfigurationError, EmailDeliveryError):
        logger.exception(
            "Password reset email delivery failed."
        )

    return MessageResponse(message=generic_message)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
)
def reset_password(
    data: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:

    try:
        reset_user_password(
            db=db,
            token=data.token,
            new_password=data.password,
        )

    except InvalidPasswordResetTokenError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "The password reset link is invalid, expired, "
                "or has already been used."
            ),
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    return MessageResponse(
        message=(
            "Your password has been reset successfully. "
            "Please log in using your new password."
        )
    )
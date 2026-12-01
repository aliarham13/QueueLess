
from uuid import UUID

import jwt
from datetime import datetime, timezone

from app.db.models.customer import Customer, CustomerSession
from fastapi import (
    Depends,
    HTTPException,
    status,
    Request,
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models.user import (
    User,
    BlacklistedToken,
    RefreshToken,
)
from settings import settings
from app.db.models.business import Business

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
) -> dict:

    if credentials is None:
        raise _unauthorized()

    if credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={
                "require": [
                    "sub",
                    "jti",
                    "family_id",
                    "type",
                    "ver",
                    "iat",
                    "exp",
                ],
            },
        )

        if payload.get("type") != "access":
            raise _unauthorized()

        # Validate identifiers before using them in database queries.
        UUID(payload["sub"])
        UUID(payload["jti"])
        UUID(payload["family_id"])

        if type(payload["ver"]) is not int:
            raise _unauthorized()

        return payload

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        KeyError,
    ) as error:
        raise _unauthorized() from error


def get_current_user(
    payload: dict = Depends(get_current_token_payload),
    db: Session = Depends(get_db),
) -> User:

    user_id = UUID(payload["sub"])
    token_id = UUID(payload["jti"])
    family_id = UUID(payload["family_id"])

    user = db.get(User, user_id)

    if (
        user is None
        or not user.is_active
        or not user.is_email_verified
        or user.token_version != payload["ver"]
    ):
        raise _unauthorized()

    blacklisted_token = db.scalar(
        select(BlacklistedToken.id).where(
            BlacklistedToken.jti == token_id
        )
    )

    if blacklisted_token is not None:
        raise _unauthorized()

    revoked_family_token = db.scalar(
        select(RefreshToken.id)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_not(None),
        )
        .limit(1)
    )

    if revoked_family_token is not None:
        raise _unauthorized()

    return user


def require_csrf_protection(
    request: Request,
) -> None:

    expected_origin = settings.frontend_url.rstrip("/")
    request_origin = request.headers.get("origin")

    if request_origin != expected_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid request origin.",
        )

    requested_with = request.headers.get("x-requested-with")

    if requested_with != "XMLHttpRequest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF protection header is missing or invalid.",
        )

def get_current_business(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Business:

    business = db.scalar(
        select(Business).where(
            Business.owner_id == current_user.id
        )
    )

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business profile not found. Complete business onboarding first.",
        )

    if not business.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your business account is inactive.",
        )

    return business

def get_current_customer_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
) -> dict:

    if credentials is None:
        raise _unauthorized()

    if credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={
                "require": [
                    "sub",
                    "jti",
                    "family_id",
                    "type",
                    "iat",
                    "exp",
                ],
            },
        )

        if payload.get("type") != "customer_access":
            raise _unauthorized()

        UUID(payload["sub"])
        UUID(payload["jti"])
        UUID(payload["family_id"])

        return payload

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        KeyError,
    ) as error:
        raise _unauthorized() from error


def get_current_customer(
    payload: dict = Depends(get_current_customer_token_payload),
    db: Session = Depends(get_db),
) -> Customer:

    customer_id = UUID(payload["sub"])
    family_id = UUID(payload["family_id"])
    now = datetime.now(timezone.utc)

    customer = db.get(Customer, customer_id)

    if customer is None:
        raise _unauthorized()

    # A customer must have at least one valid, non-revoked
    # refresh session belonging to this token family.
    active_session = db.scalar(
        select(CustomerSession.id)
        .where(
            CustomerSession.customer_id == customer_id,
            CustomerSession.family_id == family_id,
            CustomerSession.revoked_at.is_(None),
            CustomerSession.expires_at > now,
        )
        .limit(1)
    )

    if active_session is None:
        raise _unauthorized()

    return customer
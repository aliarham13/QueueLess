import hashlib
import secrets

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.db.models.customer import (
    Customer,
    CustomerEmailVerification,
    CustomerSession,
)
from settings import settings


class InvalidCustomerNameError(ValueError):
    pass


class CustomerVerificationResendCooldownError(Exception):
    pass


class CustomerVerificationRateLimitError(Exception):
    pass


class InvalidCustomerVerificationTokenError(Exception):
    pass


class InvalidCustomerRefreshTokenError(Exception):
    pass


class CustomerRefreshTokenReuseDetectedError(Exception):
    pass


def _hash_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def _generate_verification_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)

    return token, _hash_token(token)


def _create_access_token(
    customer_id: UUID,
    family_id: UUID,
    now: datetime,
) -> str:

    expires_at = now + timedelta(
        minutes=settings.access_token_expire_minutes
    )

    payload = {
        "sub": str(customer_id),
        "jti": str(uuid4()),
        "family_id": str(family_id),
        "type": "customer_access",
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def request_customer_email_verification(
    db: Session,
    name: str | None,
    email: str,
) -> tuple[str, str] | None:

    email = email.strip().lower()
    name = name.strip() if name else None
    now = datetime.now(timezone.utc)

    try:
        # Serialize verification requests for the same email address.
        # This prevents concurrent requests from bypassing rate limits.
        db.execute(
            text(
                """
                SELECT pg_advisory_xact_lock(
                    hashtextextended(:email, 0)
                )
                """
            ),
            {"email": email},
        )

        customer = db.scalar(
            select(Customer).where(
                Customer.email == email
            )
        )

        verification = db.scalar(
            select(CustomerEmailVerification)
            .where(
                CustomerEmailVerification.email == email
            )
            .with_for_update()
        )

        # Existing customers retain their original registered name.
        if customer is not None:
            customer_name = customer.name

        # Allow pending registrations to request another link
        # without submitting their name again.
        elif verification is not None:
            customer_name = verification.customer_name

        else:
            if not name:
                db.rollback()
                return None

            customer_name = name

        if verification is not None:
            cooldown = timedelta(
                seconds=settings.customer_email_verification_resend_cooldown_seconds
            )

            if now - verification.last_sent_at < cooldown:
                raise CustomerVerificationResendCooldownError()

            daily_send_count = verification.daily_send_count

            if verification.daily_send_date != now.date():
                daily_send_count = 0

            if daily_send_count >= 5:
                raise CustomerVerificationRateLimitError()

        else:
            daily_send_count = 0

        verification_token, verification_token_hash = (
            _generate_verification_token()
        )

        expires_at = now + timedelta(
            minutes=settings.customer_email_verification_expire_minutes
        )

        if verification is None:
            verification = CustomerEmailVerification(
                email=email,
                customer_name=customer_name,
                token_hash=verification_token_hash,
                expires_at=expires_at,
                last_sent_at=now,
                daily_send_count=1,
                daily_send_date=now.date(),
            )

            db.add(verification)

        else:
            verification.customer_name = customer_name
            verification.token_hash = verification_token_hash
            verification.expires_at = expires_at
            verification.last_sent_at = now
            verification.daily_send_count = daily_send_count + 1
            verification.daily_send_date = now.date()
            verification.consumed_at = None

        db.commit()

        return email, verification_token

    except Exception:
        db.rollback()
        raise


def invalidate_customer_email_verification(
    db: Session,
    email: str,
    token: str,
) -> None:

    email = email.strip().lower()
    token_hash = _hash_token(token)
    now = datetime.now(timezone.utc)

    try:
        verification = db.scalar(
            select(CustomerEmailVerification)
            .where(
                CustomerEmailVerification.email == email,
                CustomerEmailVerification.token_hash == token_hash,
            )
            .with_for_update()
        )

        if verification is not None:
            verification.consumed_at = now
            db.commit()
        else:
            db.rollback()

    except Exception:
        db.rollback()
        raise


def verify_customer_email(
    db: Session,
    token: str,
) -> tuple[Customer, str, str]:

    token_hash = _hash_token(token)
    now = datetime.now(timezone.utc)

    try:
        verification = db.scalar(
            select(CustomerEmailVerification)
            .where(
                CustomerEmailVerification.token_hash == token_hash
            )
            .with_for_update()
        )

        if (
            verification is None
            or verification.consumed_at is not None
            or verification.expires_at <= now
        ):
            raise InvalidCustomerVerificationTokenError()

        customer = db.scalar(
            select(Customer)
            .where(
                Customer.email == verification.email
            )
            .with_for_update()
        )

        # Create a customer only after successful email verification.
        if customer is None:
            customer = Customer(
                name=verification.customer_name,
                email=verification.email,
                phone_number=None,
                phone_verified_at=None,
            )

            db.add(customer)
            db.flush()

        # Never overwrite an existing customer's name.
        verification.consumed_at = now

        # Create a new independent customer refresh-token family.
        family_id = uuid4()
        refresh_token = secrets.token_urlsafe(64)

        session_expires_at = now + timedelta(
            days=settings.customer_refresh_token_expire_days
        )

        customer_session = CustomerSession(
            customer_id=customer.id,
            family_id=family_id,
            token_hash=_hash_token(refresh_token),
            expires_at=session_expires_at,
            last_used_at=now,
        )

        db.add(customer_session)

        access_token = _create_access_token(
            customer_id=customer.id,
            family_id=family_id,
            now=now,
        )

        db.commit()
        db.refresh(customer)

        return customer, access_token, refresh_token

    except Exception:
        db.rollback()
        raise


def refresh_customer_access_token(
    db: Session,
    raw_refresh_token: str,
) -> tuple[Customer, str, str]:

    token_hash = _hash_token(raw_refresh_token)
    now = datetime.now(timezone.utc)

    try:
        customer_session = db.scalar(
            select(CustomerSession)
            .where(
                CustomerSession.token_hash == token_hash
            )
            .with_for_update()
        )

        if customer_session is None:
            raise InvalidCustomerRefreshTokenError()

        # A consumed refresh token being presented again indicates reuse.
        if (
            customer_session.used_at is not None
            or customer_session.replaced_by_id is not None
        ):
            db.execute(
                update(CustomerSession)
                .where(
                    CustomerSession.family_id == customer_session.family_id,
                    CustomerSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )

            db.commit()

            raise CustomerRefreshTokenReuseDetectedError()

        if customer_session.revoked_at is not None:
            raise InvalidCustomerRefreshTokenError()

        if customer_session.expires_at <= now:
            db.execute(
                update(CustomerSession)
                .where(
                    CustomerSession.family_id == customer_session.family_id,
                    CustomerSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )

            db.commit()

            raise InvalidCustomerRefreshTokenError()

        customer = db.get(
            Customer,
            customer_session.customer_id,
        )

        if customer is None:
            raise InvalidCustomerRefreshTokenError()

        new_refresh_token = secrets.token_urlsafe(64)

        new_customer_session = CustomerSession(
            customer_id=customer.id,
            family_id=customer_session.family_id,
            token_hash=_hash_token(new_refresh_token),

            # Preserve the original absolute session expiry.
            expires_at=customer_session.expires_at,
            last_used_at=now,
        )

        db.add(new_customer_session)
        db.flush()

        customer_session.used_at = now
        customer_session.last_used_at = now
        customer_session.replaced_by_id = new_customer_session.id

        access_token = _create_access_token(
            customer_id=customer.id,
            family_id=customer_session.family_id,
            now=now,
        )

        db.commit()

        return customer, access_token, new_refresh_token

    except Exception:
        db.rollback()
        raise


def logout_customer_session(
    db: Session,
    customer_id: UUID,
    family_id: UUID,
) -> None:

    now = datetime.now(timezone.utc)

    try:
        db.execute(
            update(CustomerSession)
            .where(
                CustomerSession.customer_id == customer_id,
                CustomerSession.family_id == family_id,
                CustomerSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise


def logout_all_customer_sessions(
    db: Session,
    customer_id: UUID,
) -> None:

    now = datetime.now(timezone.utc)

    try:
        db.execute(
            update(CustomerSession)
            .where(
                CustomerSession.customer_id == customer_id,
                CustomerSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise
import hashlib
import secrets

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.user import (
    User,
    EmailVerificationToken,
    RefreshToken,
    BlacklistedToken,
    PasswordResetToken,
)
from app.services.password import (
    hash_password,
    verify_password,
    validate_password,
)
from settings import settings


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidFullNameError(ValueError):
    pass


class InvalidVerificationTokenError(Exception):
    pass


class VerificationResendCooldownError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class EmailNotVerifiedError(Exception):
    pass


class InactiveUserError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


class RefreshTokenReuseDetectedError(Exception):
    pass


class InvalidPasswordResetTokenError(Exception):
    pass


def _hash_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def _generate_verification_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)

    return token, _hash_token(token)


def register_user(
    db: Session,
    full_name: str,
    email: str,
    password: str,
) -> tuple[User, str]:

    full_name = full_name.strip()
    email = email.strip().lower()

    if not full_name:
        raise InvalidFullNameError("Full name cannot be empty.")

    validate_password(password)

    if len(password.encode("utf-8")) > 1024:
        raise ValueError("Password is too long.")

    try:
        existing_user = db.scalar(
            select(User).where(User.email == email)
        )

        if existing_user:
            raise EmailAlreadyRegisteredError(
                "An account with this email already exists."
            )

        hashed_password = hash_password(password)

        verification_token, verification_token_hash = (
            _generate_verification_token()
        )

        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.email_verification_expire_minutes
        )

        user = User(
            full_name=full_name,
            email=email,
            password_hash=hashed_password,
            is_email_verified=False,
            is_active=True,
        )

        db.add(user)
        db.flush()

        email_token = EmailVerificationToken(
            user_id=user.id,
            token_hash=verification_token_hash,
            expires_at=expires_at,
        )

        db.add(email_token)

        db.commit()
        db.refresh(user)

        return user, verification_token

    except IntegrityError as error:
        db.rollback()

        diagnostic = getattr(error.orig, "diag", None)
        constraint_name = getattr(
            diagnostic,
            "constraint_name",
            None,
        )

        if constraint_name == "users_email_key":
            raise EmailAlreadyRegisteredError(
                "An account with this email already exists."
            ) from error

        raise

    except Exception:
        db.rollback()
        raise


def verify_email(
    db: Session,
    token: str,
) -> User:

    token_hash = _hash_token(token)
    now = datetime.now(timezone.utc)

    try:
        user_id = db.scalar(
            select(EmailVerificationToken.user_id).where(
                EmailVerificationToken.token_hash == token_hash
            )
        )

        if user_id is None:
            raise InvalidVerificationTokenError(
                "The verification link is invalid or has expired."
            )

        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        if user is None or user.is_email_verified:
            raise InvalidVerificationTokenError(
                "The verification link is invalid or has expired."
            )

        email_token = db.scalar(
            select(EmailVerificationToken)
            .where(
                EmailVerificationToken.token_hash == token_hash,
                EmailVerificationToken.user_id == user.id,
            )
            .with_for_update()
        )

        if (
            email_token is None
            or email_token.used_at is not None
            or email_token.expires_at <= now
        ):
            raise InvalidVerificationTokenError(
                "The verification link is invalid or has expired."
            )

        email_token.used_at = now
        user.is_email_verified = True
        user.email_verified_at = now

        db.commit()
        db.refresh(user)

        return user

    except Exception:
        db.rollback()
        raise


def resend_verification_token(
    db: Session,
    email: str,
) -> tuple[User, str] | None:

    email = email.strip().lower()
    now = datetime.now(timezone.utc)

    try:
        user = db.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
        )

        if user is None or user.is_email_verified:
            return None

        latest_token = db.scalar(
            select(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id
            )
            .order_by(
                EmailVerificationToken.created_at.desc()
            )
            .limit(1)
        )

        if latest_token is not None:
            cooldown = timedelta(
                seconds=settings.email_verification_resend_cooldown_seconds
            )

            if now - latest_token.created_at < cooldown:
                raise VerificationResendCooldownError()

        db.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        verification_token, verification_token_hash = (
            _generate_verification_token()
        )

        expires_at = now + timedelta(
            minutes=settings.email_verification_expire_minutes
        )

        email_token = EmailVerificationToken(
            user_id=user.id,
            token_hash=verification_token_hash,
            expires_at=expires_at,
        )

        db.add(email_token)

        db.commit()
        db.refresh(user)

        return user, verification_token

    except Exception:
        db.rollback()
        raise


def request_password_reset(
    db: Session,
    email: str,
) -> tuple[User, str] | None:

    email = email.strip().lower()
    now = datetime.now(timezone.utc)

    try:
        user = db.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
        )

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):
            db.rollback()
            return None

        latest_token = db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id)
            .order_by(PasswordResetToken.created_at.desc())
            .limit(1)
        )

        if latest_token is not None:
            cooldown = timedelta(
                seconds=settings.password_reset_resend_cooldown_seconds
            )

            if now - latest_token.created_at < cooldown:
                db.rollback()
                return None

        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_token(raw_token)

        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(
                minutes=settings.password_reset_expire_minutes
            ),
        )

        db.add(reset_token)
        db.commit()

        return user, raw_token

    except Exception:
        db.rollback()
        raise


def reset_user_password(
    db: Session,
    token: str,
    new_password: str,
) -> None:

    now = datetime.now(timezone.utc)
    token_hash = _hash_token(token)

    if len(new_password.encode("utf-8")) > 1024:
        raise ValueError("Password is too long.")

    try:
        user_id = db.scalar(
            select(PasswordResetToken.user_id).where(
                PasswordResetToken.token_hash == token_hash
            )
        )

        if user_id is None:
            raise InvalidPasswordResetTokenError()

        # Always lock the user before locking the reset token.
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):
            raise InvalidPasswordResetTokenError()

        reset_token = db.scalar(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.user_id == user.id,
            )
            .with_for_update()
        )

        if (
            reset_token is None
            or reset_token.used_at is not None
            or reset_token.expires_at <= now
        ):
            raise InvalidPasswordResetTokenError()

        # Do not allow the user to reuse their current password.
        if verify_password(new_password, user.password_hash):
            raise ValueError(
                "Your new password must be different from your current password."
            )

        # Enforce the same password policy as registration.
        validate_password(new_password)

        user.password_hash = hash_password(new_password)

        # Invalidate all previously issued access tokens.
        user.token_version += 1

        # Revoke all refresh-token sessions.
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        # Consume the reset token and invalidate any other reset links.
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise


def _create_access_token(
    user_id,
    family_id,
    token_version: int,
    now: datetime,
) -> str:

    expires_at = now + timedelta(
        minutes=settings.access_token_expire_minutes
    )

    payload = {
        "sub": str(user_id),
        "jti": str(uuid4()),
        "family_id": str(family_id),
        "type": "access",
        "ver": token_version,
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def login_user(
    db: Session,
    email: str,
    password: str,
) -> tuple[User, str, str]:

    email = email.strip().lower()

    try:
        user = db.scalar(
            select(User).where(User.email == email)
        )

        if user is None or not verify_password(
            password,
            user.password_hash if user else "",
        ):
            raise InvalidCredentialsError()

        if not user.is_active:
            raise InactiveUserError()

        if not user.is_email_verified:
            raise EmailNotVerifiedError()

        now = datetime.now(timezone.utc)

        family_id = uuid4()
        refresh_token = secrets.token_urlsafe(64)

        refresh_token_record = RefreshToken(
            user_id=user.id,
            family_id=family_id,
            token_hash=_hash_token(refresh_token),
            expires_at=now + timedelta(
                days=settings.refresh_token_expire_days
            ),
        )

        db.add(refresh_token_record)

        access_token = _create_access_token(
            user_id=user.id,
            family_id=family_id,
            token_version=user.token_version,
            now=now,
        )

        db.commit()

        return user, access_token, refresh_token

    except Exception:
        db.rollback()
        raise


def refresh_access_token(
    db: Session,
    raw_refresh_token: str,
) -> tuple[User, str, str]:

    token_hash = _hash_token(raw_refresh_token)
    now = datetime.now(timezone.utc)

    try:
        refresh_token = db.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )

        if refresh_token is None:
            raise InvalidRefreshTokenError()

        if (
            refresh_token.used_at is not None
            or refresh_token.revoked_at is not None
        ):
            db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == refresh_token.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )

            db.commit()

            raise RefreshTokenReuseDetectedError()

        if refresh_token.expires_at <= now:
            raise InvalidRefreshTokenError()

        user = db.get(User, refresh_token.user_id)

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):
            db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == refresh_token.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )

            db.commit()

            raise InvalidRefreshTokenError()

        new_raw_token = secrets.token_urlsafe(64)

        new_refresh_token = RefreshToken(
            user_id=user.id,
            family_id=refresh_token.family_id,
            token_hash=_hash_token(new_raw_token),
            expires_at=now + timedelta(
                days=settings.refresh_token_expire_days
            ),
        )

        db.add(new_refresh_token)
        db.flush()

        refresh_token.used_at = now
        refresh_token.replaced_by_id = new_refresh_token.id

        access_token = _create_access_token(
            user_id=user.id,
            family_id=refresh_token.family_id,
            token_version=user.token_version,
            now=now,
        )

        db.commit()

        return user, access_token, new_raw_token

    except Exception:
        db.rollback()
        raise


def logout_user(
    db: Session,
    user_id: UUID,
    token_id: UUID,
    family_id: UUID,
    expires_at: datetime,
) -> None:

    now = datetime.now(timezone.utc)

    try:
        db.add(
            BlacklistedToken(
                jti=token_id,
                user_id=user_id,
                expires_at=expires_at,
            )
        )

        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise


def logout_all_user_sessions(
    db: Session,
    user_id: UUID,
) -> None:

    now = datetime.now(timezone.utc)

    try:
        db.execute(
            update(User)
            .where(User.id == user_id)
            .values(
                token_version=User.token_version + 1
            )
        )

        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        db.commit()

    except Exception:
        db.rollback()
        raise
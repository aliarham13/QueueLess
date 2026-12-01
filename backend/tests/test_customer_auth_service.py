from datetime import datetime, timedelta, timezone

import pytest

from sqlalchemy import select

from app.db.models.customer import (
    Customer,
    CustomerEmailVerification,
    CustomerSession,
)
from app.services.customer_auth import (
    InvalidCustomerVerificationTokenError,
    InvalidCustomerRefreshTokenError,
    CustomerRefreshTokenReuseDetectedError,
    request_customer_email_verification,
    verify_customer_email,
    refresh_customer_access_token,
    logout_customer_session,
    logout_all_customer_sessions,
)


def create_verified_customer(db, email="service@example.com"):
    email, token = request_customer_email_verification(
        db=db,
        name="Service Customer",
        email=email,
    )

    customer, access_token, refresh_token = verify_customer_email(
        db=db,
        token=token,
    )

    return customer, access_token, refresh_token


def test_customer_email_is_normalized(db):
    email, token = request_customer_email_verification(
        db=db,
        name="Service Customer",
        email="  SERVICE@EXAMPLE.COM  ",
    )

    assert email == "service@example.com"

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == "service@example.com"
        )
    )

    assert verification is not None

    customer, _, _ = verify_customer_email(
        db=db,
        token=token,
    )

    assert customer.email == "service@example.com"


def test_customer_is_created_only_after_verification(db):
    request_customer_email_verification(
        db=db,
        name="Service Customer",
        email="pending@example.com",
    )

    customer = db.scalar(
        select(Customer).where(
            Customer.email == "pending@example.com"
        )
    )

    assert customer is None


def test_customer_verification_rejects_invalid_token(db):
    with pytest.raises(InvalidCustomerVerificationTokenError):
        verify_customer_email(
            db=db,
            token="invalid-token-" * 4,
        )


def test_customer_refresh_rotates_refresh_token(db):
    customer, _, original_refresh_token = create_verified_customer(db)

    _, new_access_token, new_refresh_token = (
        refresh_customer_access_token(
            db=db,
            raw_refresh_token=original_refresh_token,
        )
    )

    assert new_access_token
    assert new_refresh_token
    assert new_refresh_token != original_refresh_token

    old_session = db.scalar(
        select(CustomerSession).where(
            CustomerSession.customer_id == customer.id,
            CustomerSession.used_at.is_not(None),
        )
    )

    assert old_session is not None
    assert old_session.replaced_by_id is not None


def test_customer_refresh_rejects_expired_session(db):
    customer, _, refresh_token = create_verified_customer(db)

    customer_session = db.scalar(
        select(CustomerSession).where(
            CustomerSession.customer_id == customer.id
        )
    )

    assert customer_session is not None

    customer_session.expires_at = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    db.commit()

    with pytest.raises(InvalidCustomerRefreshTokenError):
        refresh_customer_access_token(
            db=db,
            raw_refresh_token=refresh_token,
        )

    db.refresh(customer_session)

    assert customer_session.revoked_at is not None


def test_reused_customer_refresh_token_revokes_session_family(db):
    customer, _, refresh_token = create_verified_customer(db)

    # First use rotates the refresh token.
    refresh_customer_access_token(
        db=db,
        raw_refresh_token=refresh_token,
    )

    # Reusing the original token must revoke the entire family.
    with pytest.raises(CustomerRefreshTokenReuseDetectedError):
        refresh_customer_access_token(
            db=db,
            raw_refresh_token=refresh_token,
        )

    sessions = db.scalars(
        select(CustomerSession).where(
            CustomerSession.customer_id == customer.id
        )
    ).all()

    assert len(sessions) == 2
    assert all(session.revoked_at is not None for session in sessions)


def test_logout_revokes_only_requested_session_family(db):
    customer, _, first_refresh_token = create_verified_customer(
        db,
        email="logout-family@example.com",
    )

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == customer.email
        )
    )

    assert verification is not None

    verification.last_sent_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )
    db.commit()

    _, second_verification_token = request_customer_email_verification(
        db=db,
        name="Different Name",
        email=customer.email,
    )

    second_customer, _, second_refresh_token = verify_customer_email(
        db=db,
        token=second_verification_token,
    )

    assert second_customer.id == customer.id

    sessions = db.scalars(
        select(CustomerSession).where(
            CustomerSession.customer_id == customer.id
        )
    ).all()

    assert len(sessions) == 2

    first_family_id = sessions[0].family_id

    logout_customer_session(
        db=db,
        customer_id=customer.id,
        family_id=first_family_id,
    )

    with pytest.raises(InvalidCustomerRefreshTokenError):
        refresh_customer_access_token(
            db=db,
            raw_refresh_token=first_refresh_token,
        )

    # The second family must remain usable.
    _, _, rotated_token = refresh_customer_access_token(
        db=db,
        raw_refresh_token=second_refresh_token,
    )

    assert rotated_token

def test_logout_all_revokes_all_customer_sessions(db):
    customer, _, first_refresh_token = create_verified_customer(
        db,
        email="logout-all@example.com",
    )

    # Create a second independent session family for the same customer
    # by requesting and verifying another email link.
    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == customer.email
        )
    )

    verification.last_sent_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )
    db.commit()

    _, second_verification_token = request_customer_email_verification(
        db=db,
        name="A different name",
        email=customer.email,
    )

    _, _, second_refresh_token = verify_customer_email(
        db=db,
        token=second_verification_token,
    )

    logout_all_customer_sessions(
        db=db,
        customer_id=customer.id,
    )

    with pytest.raises(InvalidCustomerRefreshTokenError):
        refresh_customer_access_token(
            db=db,
            raw_refresh_token=first_refresh_token,
        )

    with pytest.raises(InvalidCustomerRefreshTokenError):
        refresh_customer_access_token(
            db=db,
            raw_refresh_token=second_refresh_token,
        )
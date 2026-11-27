import hashlib

import pytest

from sqlalchemy import select

from app.db.models.user import User, EmailVerificationToken
from app.services.auth import (
    EmailAlreadyRegisteredError,
    register_user,
)
from app.services.password import verify_password


def test_register_user_successfully(db):
    user, verification_token = register_user(
        db=db,
        full_name="Ali Arham",
        email="ALI@example.com",
        password="QueueLess@Secure123",
    )

    assert user.id is not None
    assert user.full_name == "Ali Arham"
    assert user.email == "ali@example.com"
    assert user.is_email_verified is False
    assert user.is_active is True

    assert verify_password(
        "QueueLess@Secure123",
        user.password_hash,
    )

    assert user.password_hash != "QueueLess@Secure123"
    assert verification_token


def test_register_user_stores_hashed_verification_token(db):
    user, verification_token = register_user(
        db=db,
        full_name="Ali Arham",
        email="ali@example.com",
        password="QueueLess@Secure123",
    )

    stored_token = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id
        )
    )

    expected_hash = hashlib.sha256(
        verification_token.encode("utf-8")
    ).hexdigest()

    assert stored_token is not None
    assert stored_token.token_hash == expected_hash
    assert stored_token.token_hash != verification_token
    assert stored_token.used_at is None


def test_register_user_normalizes_email_and_name(db):
    user, _ = register_user(
        db=db,
        full_name="  Ali Arham  ",
        email="  ALI@EXAMPLE.COM  ",
        password="QueueLess@Secure123",
    )

    assert user.full_name == "Ali Arham"
    assert user.email == "ali@example.com"


def test_register_user_rejects_duplicate_email(db):
    register_user(
        db=db,
        full_name="Ali Arham",
        email="ali@example.com",
        password="QueueLess@Secure123",
    )

    with pytest.raises(EmailAlreadyRegisteredError):
        register_user(
            db=db,
            full_name="Another User",
            email="ALI@example.com",
            password="AnotherSecure@123",
        )


def test_register_user_rejects_empty_name(db):
    with pytest.raises(ValueError):
        register_user(
            db=db,
            full_name="   ",
            email="ali@example.com",
            password="QueueLess@Secure123",
        )


def test_register_user_rejects_oversized_password(db):
    with pytest.raises(ValueError):
        register_user(
            db=db,
            full_name="Ali Arham",
            email="ali@example.com",
            password="a" * 1025,
        )


def test_registration_creates_user_and_token_together(db):
    user, _ = register_user(
        db=db,
        full_name="Ali Arham",
        email="ali@example.com",
        password="QueueLess@Secure123",
    )

    saved_user = db.get(User, user.id)

    saved_token = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id
        )
    )

    assert saved_user is not None
    assert saved_token is not None
import pytest

from pydantic import ValidationError

from app.schemas.auth import RegisterRequest


def test_registration_schema_accepts_valid_data():
    data = RegisterRequest(
        full_name="Ali Arham",
        email="ali@example.com",
        password="QueueLess@Secure123",
    )

    assert data.full_name == "Ali Arham"
    assert data.email == "ali@example.com"


def test_registration_schema_rejects_invalid_email():
    with pytest.raises(ValidationError):
        RegisterRequest(
            full_name="Ali Arham",
            email="invalid-email",
            password="QueueLess@Secure123",
        )


def test_registration_schema_rejects_short_password():
    with pytest.raises(ValidationError):
        RegisterRequest(
            full_name="Ali Arham",
            email="ali@example.com",
            password="short",
        )


def test_registration_schema_rejects_missing_fields():
    with pytest.raises(ValidationError):
        RegisterRequest(
            full_name="Ali Arham",
            email="ali@example.com",
        )
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from fastapi import HTTPException

from sqlalchemy import select

from app.api.dependencies import get_current_business
from app.db.models.business import Business
from app.db.models.audit import AuditLog
from app.db.models.user import User
from app.services.business import (
    BusinessAlreadyExistsError,
    InvalidBusinessDataError,
    create_business,
    get_business_by_owner,
    update_business,
)

from fastapi.testclient import TestClient

from main import app
from app.db.database import get_db
from app.services.password import hash_password
from settings import settings

def create_test_user(db, email=None):
    user = User(
        full_name="Test User",
        email=email or f"{uuid4()}@example.com",
        password_hash="test-password-hash",
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    return user


def test_create_business(db):
    user = create_test_user(db)

    business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Test Restaurant",
            "category": "Restaurant",
            "description": "A test business",
            "contact_email": "restaurant@example.com",
            "contact_phone": "+923001234567",
            "address": "Lahore",
        },
    )

    assert business.id is not None
    assert business.owner_id == user.id
    assert business.name == "Test Restaurant"
    assert business.category == "Restaurant"
    assert business.is_active is True


def test_create_business_trims_required_fields(db):
    user = create_test_user(db)

    business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "  Test Business  ",
            "category": "  Retail  ",
        },
    )

    assert business.name == "Test Business"
    assert business.category == "Retail"


def test_create_business_rejects_empty_name(db):
    user = create_test_user(db)

    with pytest.raises(InvalidBusinessDataError):
        create_business(
            db=db,
            owner_id=user.id,
            business_data={
                "name": "   ",
                "category": "Restaurant",
            },
        )


def test_create_business_rejects_empty_category(db):
    user = create_test_user(db)

    with pytest.raises(InvalidBusinessDataError):
        create_business(
            db=db,
            owner_id=user.id,
            business_data={
                "name": "Test Business",
                "category": "   ",
            },
        )


def test_user_cannot_create_multiple_businesses(db):
    user = create_test_user(db)

    business_data = {
        "name": "First Business",
        "category": "Retail",
    }

    create_business(
        db=db,
        owner_id=user.id,
        business_data=business_data,
    )

    with pytest.raises(BusinessAlreadyExistsError):
        create_business(
            db=db,
            owner_id=user.id,
            business_data={
                "name": "Second Business",
                "category": "Restaurant",
            },
        )


def test_get_business_by_owner(db):
    user = create_test_user(db)

    created_business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Test Business",
            "category": "Retail",
        },
    )

    business = get_business_by_owner(
        db=db,
        owner_id=user.id,
    )

    assert business is not None
    assert business.id == created_business.id


def test_get_business_returns_none_for_user_without_business(db):
    user = create_test_user(db)

    business = get_business_by_owner(
        db=db,
        owner_id=user.id,
    )

    assert business is None


def test_update_business(db):
    user = create_test_user(db)

    business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Old Business Name",
            "category": "Retail",
            "description": "Old description",
        },
    )

    updated_business = update_business(
        db=db,
        business=business,
        business_data={
            "name": "New Business Name",
            "description": "Updated description",
        },
    )

    assert updated_business.name == "New Business Name"
    assert updated_business.category == "Retail"
    assert updated_business.description == "Updated description"


def test_update_business_can_clear_optional_fields(db):
    user = create_test_user(db)

    business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Test Business",
            "category": "Retail",
            "description": "Some description",
            "contact_phone": "+923001234567",
        },
    )

    updated_business = update_business(
        db=db,
        business=business,
        business_data={
            "description": None,
            "contact_phone": None,
        },
    )

    assert updated_business.description is None
    assert updated_business.contact_phone is None


def test_update_business_rejects_empty_name(db):
    user = create_test_user(db)

    business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Test Business",
            "category": "Retail",
        },
    )

    with pytest.raises(InvalidBusinessDataError):
        update_business(
            db=db,
            business=business,
            business_data={
                "name": "   ",
            },
        )


def test_update_business_rejects_empty_update(db):
    user = create_test_user(db)

    business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Test Business",
            "category": "Retail",
        },
    )

    with pytest.raises(InvalidBusinessDataError):
        update_business(
            db=db,
            business=business,
            business_data={},
        )


def test_users_cannot_access_each_others_businesses(db):
    first_user = create_test_user(db)
    second_user = create_test_user(db)

    first_business = create_business(
        db=db,
        owner_id=first_user.id,
        business_data={
            "name": "First Business",
            "category": "Retail",
        },
    )

    second_business = get_business_by_owner(
        db=db,
        owner_id=second_user.id,
    )

    assert second_business is None
    assert first_business.owner_id != second_user.id


def test_get_current_business_returns_owned_business(db):
    user = create_test_user(db)

    created_business = create_business(
        db=db,
        owner_id=user.id,
        business_data={
            "name": "Test Business",
            "category": "Retail",
        },
    )

    business = get_current_business(
        current_user=user,
        db=db,
    )

    assert business.id == created_business.id


def test_get_current_business_rejects_user_without_business(db):
    user = create_test_user(db)

    with pytest.raises(HTTPException) as error:
        get_current_business(
            current_user=user,
            db=db,
        )

    assert error.value.status_code == 404


def test_concurrent_business_creation_allows_only_one_owner_record(
    test_session_factory,
):
    user_email = f"{uuid4()}@example.com"

    with test_session_factory() as db:
        user = create_test_user(
            db,
            email=user_email,
        )
        user_id = user.id
        db.commit()

    barrier = Barrier(2)

    def create_business_concurrently(name):
        with test_session_factory() as db:
            barrier.wait()

            try:
                business = create_business(
                    db=db,
                    owner_id=user_id,
                    business_data={
                        "name": name,
                        "category": "Retail",
                    },
                )

                return ("created", business.id)

            except BusinessAlreadyExistsError:
                return ("duplicate", None)

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                create_business_concurrently,
                "Business One",
            )

            second = executor.submit(
                create_business_concurrently,
                "Business Two",
            )

            results = [
                first.result(),
                second.result(),
            ]

        assert sum(
            result[0] == "created"
            for result in results
        ) == 1

        assert sum(
            result[0] == "duplicate"
            for result in results
        ) == 1

        with test_session_factory() as db:
            businesses = db.scalars(
                select(Business).where(
                    Business.owner_id == user_id
                )
            ).all()

            assert len(businesses) == 1

    finally:
        with test_session_factory() as db:
            db.query(AuditLog).filter(
                AuditLog.business_id.in_(
                    select(Business.id).where(
                        Business.owner_id == user_id
                    )
                )
            ).delete(synchronize_session=False)

            db.query(Business).filter(
                Business.owner_id == user_id
            ).delete()

            db.query(User).filter(
                User.id == user_id
            ).delete()

            db.commit()

@pytest.fixture
def business_client(db, monkeypatch):
    def override_get_db():
        yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db,
    )

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def create_authenticated_test_user(db, email):
    password = "QueueLess@Secure123"

    user = User(
        full_name="Test Business Owner",
        email=email,
        password_hash=hash_password(password),
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    return user, password


def authenticate_test_user(client, email, password):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 200

    access_token = response.json()["access_token"]

    return {
        "Authorization": f"Bearer {access_token}",
    }


def test_create_business_endpoint(
    business_client,
    db,
):
    user, password = create_authenticated_test_user(
        db,
        "business-owner@example.com",
    )

    headers = authenticate_test_user(
        business_client,
        user.email,
        password,
    )

    response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "Test Restaurant",
            "category": "Restaurant",
            "description": "A test restaurant",
            "contact_email": "restaurant@example.com",
            "contact_phone": "+923001234567",
            "address": "Lahore",
        },
        headers=headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "Test Restaurant"
    assert data["category"] == "Restaurant"
    assert data["owner_id"] == str(user.id)
    assert data["is_active"] is True


def test_create_business_endpoint_rejects_duplicate(
    business_client,
    db,
):
    user, password = create_authenticated_test_user(
        db,
        "duplicate-business@example.com",
    )

    headers = authenticate_test_user(
        business_client,
        user.email,
        password,
    )

    payload = {
        "name": "First Business",
        "category": "Retail",
    }

    first_response = business_client.post(
        "/api/v1/businesses/",
        json=payload,
        headers=headers,
    )

    second_response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "Second Business",
            "category": "Restaurant",
        },
        headers=headers,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409

    assert second_response.json()["detail"] == (
        "You already have a registered business."
    )

def test_create_business_endpoint_rejects_invalid_data(
    business_client,
    db,
    monkeypatch,
):
    user, password = create_authenticated_test_user(
        db,
        "invalid-business@example.com",
    )

    headers = authenticate_test_user(
        business_client,
        user.email,
        password,
    )

    def raise_invalid_business_data(**kwargs):
        raise InvalidBusinessDataError("Invalid business data.")

    monkeypatch.setattr(
        "app.api.routes.business.create_business",
        raise_invalid_business_data,
    )

    response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "Test Business",
            "category": "Retail",
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid business data."

def test_get_my_business_endpoint(
    business_client,
    db,
):
    user, password = create_authenticated_test_user(
        db,
        "get-business@example.com",
    )

    headers = authenticate_test_user(
        business_client,
        user.email,
        password,
    )

    create_response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "My Restaurant",
            "category": "Restaurant",
        },
        headers=headers,
    )

    assert create_response.status_code == 201

    response = business_client.get(
        "/api/v1/businesses/me",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == create_response.json()["id"]
    assert data["owner_id"] == str(user.id)
    assert data["name"] == "My Restaurant"


def test_update_my_business_endpoint(
    business_client,
    db,
):
    user, password = create_authenticated_test_user(
        db,
        "update-business@example.com",
    )

    headers = authenticate_test_user(
        business_client,
        user.email,
        password,
    )

    create_response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "Old Business Name",
            "category": "Retail",
            "description": "Old description",
        },
        headers=headers,
    )

    assert create_response.status_code == 201

    response = business_client.patch(
        "/api/v1/businesses/me",
        json={
            "name": "Updated Business Name",
            "description": "Updated description",
        },
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["name"] == "Updated Business Name"
    assert data["category"] == "Retail"
    assert data["description"] == "Updated description"

def test_update_my_business_endpoint_rejects_invalid_data(
    business_client,
    db,
    monkeypatch,
):
    user, password = create_authenticated_test_user(
        db,
        "invalid-update@example.com",
    )

    headers = authenticate_test_user(
        business_client,
        user.email,
        password,
    )

    create_response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "Original Business",
            "category": "Retail",
        },
        headers=headers,
    )

    assert create_response.status_code == 201

    def raise_invalid_business_data(**kwargs):
        raise InvalidBusinessDataError("Invalid business data.")

    monkeypatch.setattr(
        "app.api.routes.business.update_business",
        raise_invalid_business_data,
    )

    response = business_client.patch(
        "/api/v1/businesses/me",
        json={
            "name": "Updated Business",
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid business data."

def test_business_endpoints_reject_unauthenticated_requests(
    business_client,
):
    create_response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "Test Business",
            "category": "Retail",
        },
    )

    get_response = business_client.get(
        "/api/v1/businesses/me",
    )

    update_response = business_client.patch(
        "/api/v1/businesses/me",
        json={
            "name": "Updated Business",
        },
    )

    assert create_response.status_code == 401
    assert get_response.status_code == 401
    assert update_response.status_code == 401


def test_user_cannot_access_another_users_business(
    business_client,
    db,
):
    first_user, first_password = create_authenticated_test_user(
        db,
        "first-owner@example.com",
    )

    second_user, second_password = create_authenticated_test_user(
        db,
        "second-owner@example.com",
    )

    first_headers = authenticate_test_user(
        business_client,
        first_user.email,
        first_password,
    )

    second_headers = authenticate_test_user(
        business_client,
        second_user.email,
        second_password,
    )

    create_response = business_client.post(
        "/api/v1/businesses/",
        json={
            "name": "First User Business",
            "category": "Retail",
        },
        headers=first_headers,
    )

    assert create_response.status_code == 201

    # The second user has no business of their own.
    get_response = business_client.get(
        "/api/v1/businesses/me",
        headers=second_headers,
    )

    update_response = business_client.patch(
        "/api/v1/businesses/me",
        json={
            "name": "Unauthorized Update",
        },
        headers=second_headers,
    )

    assert get_response.status_code == 404
    assert update_response.status_code == 404

    # Verify that the first user's business remains unchanged.
    first_business_response = business_client.get(
        "/api/v1/businesses/me",
        headers=first_headers,
    )

    assert first_business_response.status_code == 200

    assert (
        first_business_response.json()["name"]
        == "First User Business"
    )
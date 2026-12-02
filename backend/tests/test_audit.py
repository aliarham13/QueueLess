from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.database import get_db
from app.db.models.audit import AuditLog
from app.db.models.business import Business
from app.db.models.user import User
from app.services.auth import login_user
from app.services.password import hash_password
from main import app


@pytest.fixture
def audit_client(db, monkeypatch):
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


def create_authenticated_business(db):
    email = f"{uuid4()}@example.com"
    password = "AuditTest@Secure123"

    user = User(
        full_name="Audit Test User",
        email=email,
        password_hash=hash_password(password),
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    # Set the actor before creating the business.
    # The audit listener reads this information during flush.
    db.info["audit_actor_type"] = "user"
    db.info["audit_actor_id"] = user.id

    business = Business(
        owner_id=user.id,
        name="Audit Test Business",
        category="General",
        is_active=True,
    )

    db.add(business)
    db.flush()

    # Use the project's actual authentication service.
    _, access_token, _ = login_user(
        db=db,
        email=email,
        password=password,
    )

    return user, business, access_token


def test_audit_logs_require_authentication(audit_client):
    response = audit_client.get(
        "/api/v1/audit-logs/"
    )

    assert response.status_code == 401


def test_business_owner_can_view_own_audit_logs(
    audit_client,
    db,
):
    user, business, access_token = (
        create_authenticated_business(db)
    )

    response = audit_client.get(
        "/api/v1/audit-logs/",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] >= 1
    assert data["items"]

    assert all(
        item["business_id"] == str(business.id)
        for item in data["items"]
    )

    creation_log = next(
        (
            item
            for item in data["items"]
            if item["action"] == "business.created"
        ),
        None,
    )

    assert creation_log is not None
    assert creation_log["actor_type"] == "user"
    assert creation_log["actor_id"] == str(user.id)


def test_audit_logs_are_isolated_between_businesses(
    audit_client,
    db,
):
    _, first_business, first_access_token = (
        create_authenticated_business(db)
    )

    _, second_business, _ = create_authenticated_business(db)

    response = audit_client.get(
        "/api/v1/audit-logs/",
        headers={
            "Authorization": f"Bearer {first_access_token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["items"]

    assert all(
        item["business_id"] == str(first_business.id)
        for item in data["items"]
    )

    assert all(
        item["business_id"] != str(second_business.id)
        for item in data["items"]
    )


def test_audit_logs_support_pagination(
    audit_client,
    db,
):
    _, _, access_token = create_authenticated_business(db)

    response = audit_client.get(
        "/api/v1/audit-logs/",
        params={
            "limit": 1,
            "offset": 0,
        },
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["limit"] == 1
    assert data["offset"] == 0
    assert len(data["items"]) <= 1
    assert data["total"] >= len(data["items"])


def test_audit_logs_support_action_filter(
    audit_client,
    db,
):
    _, _, access_token = create_authenticated_business(db)

    response = audit_client.get(
        "/api/v1/audit-logs/",
        params={
            "action": "business.created",
        },
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["items"]

    assert all(
        item["action"] == "business.created"
        for item in data["items"]
    )


def test_audit_logs_cannot_be_updated(db):
    _, business, _ = create_authenticated_business(db)

    audit_log = db.scalar(
        select(AuditLog).where(
            AuditLog.business_id == business.id,
            AuditLog.action == "business.created",
        )
    )

    assert audit_log is not None

    audit_log.details = {
        "modified": True,
    }

    with pytest.raises(
        ValueError,
        match="immutable",
    ):
        db.flush()

    db.rollback()


def test_audit_logs_cannot_be_deleted(db):
    _, business, _ = create_authenticated_business(db)

    audit_log = db.scalar(
        select(AuditLog).where(
            AuditLog.business_id == business.id,
            AuditLog.action == "business.created",
        )
    )

    assert audit_log is not None

    db.delete(audit_log)

    with pytest.raises(
        ValueError,
        match="cannot be deleted",
    ):
        db.flush()

    db.rollback()

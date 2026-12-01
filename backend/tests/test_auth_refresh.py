from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db.database import get_db
from app.db.models.user import User, RefreshToken
from app.services.auth import (
    InvalidRefreshTokenError,
    RefreshTokenReuseDetectedError,
    _hash_token,
    refresh_access_token,
)
from app.services.password import hash_password
from main import app
from settings import settings


def create_user(
    db,
    email="refresh@example.com",
    password="QueueLess@Secure123",
    is_email_verified=True,
    is_active=True,
):
    user = User(
        full_name="Refresh Test User",
        email=email,
        password_hash=hash_password(password),
        is_email_verified=is_email_verified,
        is_active=is_active,
        email_verified_at=(
            datetime.now(timezone.utc)
            if is_email_verified
            else None
        ),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def create_refresh_token(
    db,
    user,
    family_id=None,
    expires_at=None,
):
    from secrets import token_urlsafe

    raw_token = token_urlsafe(64)

    record = RefreshToken(
        user_id=user.id,
        family_id=family_id or uuid4(),
        token_hash=_hash_token(raw_token),
        expires_at=(
            expires_at
            or datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_expire_days)
        ),
    )

    db.add(record)
    db.commit()
    db.refresh(record)

    return raw_token, record


def test_refresh_token_rotates_successfully(db):
    user = create_user(db)
    raw_token, old_record = create_refresh_token(db, user)

    refreshed_user, access_token, new_raw_token = (
        refresh_access_token(
            db=db,
            raw_refresh_token=raw_token,
        )
    )

    assert refreshed_user.id == user.id
    assert access_token
    assert new_raw_token
    assert new_raw_token != raw_token

    db.refresh(old_record)

    assert old_record.used_at is not None
    assert old_record.replaced_by_id is not None

    new_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash_token(new_raw_token)
        )
    )

    assert new_record is not None
    assert new_record.user_id == user.id
    assert new_record.family_id == old_record.family_id
    assert new_record.used_at is None
    assert new_record.revoked_at is None


def test_refresh_token_reuse_revokes_entire_family(db):
    user = create_user(db)
    raw_token, old_record = create_refresh_token(db, user)

    _, _, new_raw_token = refresh_access_token(
        db=db,
        raw_refresh_token=raw_token,
    )

    with pytest.raises(RefreshTokenReuseDetectedError):
        refresh_access_token(
            db=db,
            raw_refresh_token=raw_token,
        )

    db.refresh(old_record)

    new_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash_token(new_raw_token)
        )
    )

    assert old_record.revoked_at is not None
    assert new_record is not None
    assert new_record.revoked_at is not None


def test_refresh_rejects_unknown_token(db):
    with pytest.raises(InvalidRefreshTokenError):
        refresh_access_token(
            db=db,
            raw_refresh_token="unknown-refresh-token",
        )


def test_refresh_rejects_expired_token(db):
    user = create_user(db)

    raw_token, _ = create_refresh_token(
        db,
        user,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )

    with pytest.raises(InvalidRefreshTokenError):
        refresh_access_token(
            db=db,
            raw_refresh_token=raw_token,
        )


def test_refresh_rejects_inactive_user_and_revokes_family(db):
    user = create_user(db)
    raw_token, record = create_refresh_token(db, user)

    user.is_active = False
    db.commit()

    with pytest.raises(InvalidRefreshTokenError):
        refresh_access_token(
            db=db,
            raw_refresh_token=raw_token,
        )

    db.refresh(record)

    assert record.revoked_at is not None


def test_refresh_endpoint_rotates_cookie(db):
    # This test uses the application's normal dependency override.
    if db is None:
        pytest.skip("Database fixture is required.")

    user = create_user(db)
    raw_token, _ = create_refresh_token(db, user)

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            test_client.cookies.set(
                "queueless_refresh_token",
                raw_token,
                path=f"{settings.api_prefix}/auth",
            )

            response = test_client.post(
                f"{settings.api_prefix}/auth/refresh",
                headers={
                    "Origin": settings.frontend_url.rstrip("/"),
                    "X-Requested-With": "XMLHttpRequest",
                },
            )

        assert response.status_code == 200

        data = response.json()

        assert data["access_token"]
        assert data["token_type"] == "bearer"
        assert data["user"]["id"] == str(user.id)

        set_cookie = response.headers.get("set-cookie", "").lower()

        assert "queueless_refresh_token=" in set_cookie
        assert "httponly" in set_cookie

    finally:
        app.dependency_overrides.pop(get_db, None)


def test_refresh_endpoint_rejects_missing_cookie(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            response = test_client.post(
                f"{settings.api_prefix}/auth/refresh",
                headers={
                    "Origin": settings.frontend_url.rstrip("/"),
                    "X-Requested-With": "XMLHttpRequest",
                },
            )

        assert response.status_code == 401
        assert response.json()["detail"] == "Refresh token is missing."

    finally:
        app.dependency_overrides.pop(get_db, None)

def test_refresh_endpoint_rejects_invalid_cookie(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            test_client.cookies.set(
                "queueless_refresh_token",
                "unknown-refresh-token",
                path=f"{settings.api_prefix}/auth",
            )

            response = test_client.post(
                f"{settings.api_prefix}/auth/refresh",
                headers={
                    "Origin": settings.frontend_url.rstrip("/"),
                    "X-Requested-With": "XMLHttpRequest",
                },
            )

        assert response.status_code == 401

        assert response.json()["detail"] == (
            "Refresh token is invalid or expired. "
            "Please log in again."
        )

        set_cookie = response.headers.get("set-cookie", "").lower()

        assert "queueless_refresh_token=" in set_cookie
        assert "max-age=0" in set_cookie

    finally:
        app.dependency_overrides.pop(get_db, None)

def test_refresh_endpoint_rejects_reused_cookie(db):
    user = create_user(db)

    raw_token, _ = create_refresh_token(db, user)

    # Consume the original token, making it a reused token.
    refresh_access_token(
        db=db,
        raw_refresh_token=raw_token,
    )

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            test_client.cookies.set(
                "queueless_refresh_token",
                raw_token,
                path=f"{settings.api_prefix}/auth",
            )

            response = test_client.post(
                f"{settings.api_prefix}/auth/refresh",
                headers={
                    "Origin": settings.frontend_url.rstrip("/"),
                    "X-Requested-With": "XMLHttpRequest",
                },
            )

        assert response.status_code == 401

        assert response.json()["detail"] == (
            "Refresh token is invalid or expired. "
            "Please log in again."
        )

        set_cookie = response.headers.get("set-cookie", "").lower()

        assert "queueless_refresh_token=" in set_cookie
        assert "max-age=0" in set_cookie

    finally:
        app.dependency_overrides.pop(get_db, None)


def test_refresh_endpoint_rejects_reused_cookie(db):
    user = create_user(db)

    raw_token, _ = create_refresh_token(db, user)

    # Consume the original token, making it a reused token.
    refresh_access_token(
        db=db,
        raw_refresh_token=raw_token,
    )

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            test_client.cookies.set(
                "queueless_refresh_token",
                raw_token,
                path=f"{settings.api_prefix}/auth",
            )

            response = test_client.post(
                f"{settings.api_prefix}/auth/refresh",
                headers={
                    "Origin": settings.frontend_url.rstrip("/"),
                    "X-Requested-With": "XMLHttpRequest",
                },
            )

        assert response.status_code == 401

        assert response.json()["detail"] == (
            "Refresh token is invalid or expired. "
            "Please log in again."
        )

        set_cookie = response.headers.get("set-cookie", "").lower()

        assert "queueless_refresh_token=" in set_cookie
        assert "max-age=0" in set_cookie

    finally:
        app.dependency_overrides.pop(get_db, None)

def test_concurrent_refresh_detects_token_reuse(
    test_session_factory,
):
    email = f"refresh-{uuid4().hex}@example.com"

    with test_session_factory() as db:
        user = create_user(db, email=email)
        raw_token, original_record = create_refresh_token(db, user)

        user_id = user.id
        original_record_id = original_record.id
        family_id = original_record.family_id

    barrier = Barrier(2)

    def refresh():
        db = test_session_factory()

        try:
            barrier.wait(timeout=10)

            refresh_access_token(
                db=db,
                raw_refresh_token=raw_token,
            )

            return "rotated"

        except RefreshTokenReuseDetectedError:
            return "reuse_detected"

        except InvalidRefreshTokenError:
            return "invalid"

        finally:
            db.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(lambda _: refresh(), range(2))
            )

        assert results.count("rotated") == 1
        assert results.count("reuse_detected") == 1

        with test_session_factory() as db:
            records = db.scalars(
                select(RefreshToken).where(
                    RefreshToken.family_id == family_id
                )
            ).all()

            assert len(records) == 2
            assert all(record.revoked_at is not None for record in records)

    finally:
        with test_session_factory() as db:
            db.execute(
                delete(User).where(User.id == user_id)
            )
            db.commit()
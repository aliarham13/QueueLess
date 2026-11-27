from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import delete, func, select

import app.services.auth as auth_service
from app.db.models.user import User, EmailVerificationToken
from app.services.auth import EmailAlreadyRegisteredError
from app.services.auth import InvalidVerificationTokenError

def test_concurrent_registration_with_same_email(
    test_session_factory,
    test_engine,
    monkeypatch,
):
    email = f"concurrent-{uuid4().hex}@example.com"

    barrier = Barrier(2)
    original_hash_password = auth_service.hash_password

    def synchronized_hash_password(password: str) -> str:
        # Both requests must pass the email check before either inserts.
        barrier.wait(timeout=10)
        return original_hash_password(password)

    monkeypatch.setattr(
        auth_service,
        "hash_password",
        synchronized_hash_password,
    )

    def register():
        db = test_session_factory()

        try:
            auth_service.register_user(
                db=db,
                full_name="Concurrent User",
                email=email,
                password="QueueLess@Secure123",
            )

            return "created"

        except EmailAlreadyRegisteredError:
            return "duplicate"

        finally:
            db.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: register(), range(2)))

        assert results.count("created") == 1
        assert results.count("duplicate") == 1

        with test_session_factory() as db:
            user_count = db.scalar(
                select(func.count())
                .select_from(User)
                .where(User.email == email)
            )

            user = db.scalar(
                select(User).where(User.email == email)
            )

            token_count = db.scalar(
                select(func.count())
                .select_from(EmailVerificationToken)
                .where(EmailVerificationToken.user_id == user.id)
            )

            assert user_count == 1
            assert token_count == 1

    finally:
        # Remove this test's committed records.
        with test_session_factory() as db:
            db.execute(
                delete(User).where(User.email == email)
            )
            db.commit()

def test_concurrent_email_verification_with_same_token(
    test_session_factory,
):
    email = f"verify-{uuid4().hex}@example.com"

    with test_session_factory() as db:
        user, token = auth_service.register_user(
            db=db,
            full_name="Concurrent User",
            email=email,
            password="QueueLess@Secure123",
        )

    barrier = Barrier(2)

    def verify():
        db = test_session_factory()

        try:
            barrier.wait(timeout=10)

            auth_service.verify_email(
                db=db,
                token=token,
            )

            return "verified"

        except InvalidVerificationTokenError:
            return "invalid"

        finally:
            db.close()

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: verify(), range(2)))

        assert results.count("verified") == 1
        assert results.count("invalid") == 1

        with test_session_factory() as db:
            user = db.get(User, user.id)

            assert user is not None
            assert user.is_email_verified is True

    finally:
        with test_session_factory() as db:
            db.execute(
                delete(User).where(User.email == email)
            )
            db.commit()
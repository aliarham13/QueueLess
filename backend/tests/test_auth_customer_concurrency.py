from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete, func, select

from app.db.models.customer import (
    Customer,
    CustomerEmailVerification,
    CustomerSession,
)
from app.services.customer_auth import (
    CustomerVerificationResendCooldownError,
    InvalidCustomerVerificationTokenError,
    CustomerRefreshTokenReuseDetectedError,
    request_customer_email_verification,
    verify_customer_email,
    refresh_customer_access_token,
)


def cleanup_customer_data(session_factory, email):
    with session_factory() as db:
        customer = db.scalar(
            select(Customer).where(Customer.email == email)
        )

        if customer is not None:
            db.execute(
                delete(CustomerSession).where(
                    CustomerSession.customer_id == customer.id
                )
            )

            db.execute(
                delete(Customer).where(Customer.id == customer.id)
            )

        db.execute(
            delete(CustomerEmailVerification).where(
                CustomerEmailVerification.email == email
            )
        )

        db.commit()


def test_concurrent_customer_email_requests_observe_cooldown(
    test_session_factory,
):
    email = f"concurrent-{uuid4()}@example.com"
    barrier = Barrier(2)

    def request_email():
        with test_session_factory() as db:
            barrier.wait(timeout=10)

            try:
                request_customer_email_verification(
                    db=db,
                    name="Concurrent Customer",
                    email=email,
                )

                return "sent"

            except CustomerVerificationResendCooldownError:
                return "cooldown"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    lambda _: request_email(),
                    range(2),
                )
            )

        assert results.count("sent") == 1
        assert results.count("cooldown") == 1

        with test_session_factory() as db:
            verification_count = db.scalar(
                select(func.count())
                .select_from(CustomerEmailVerification)
                .where(CustomerEmailVerification.email == email)
            )

            assert verification_count == 1

    finally:
        cleanup_customer_data(test_session_factory, email)


def test_concurrent_customer_verification_consumes_token_once(
    test_session_factory,
):
    email = f"verify-concurrent-{uuid4()}@example.com"

    with test_session_factory() as db:
        _, verification_token = request_customer_email_verification(
            db=db,
            name="Concurrent Verification Customer",
            email=email,
        )

    barrier = Barrier(2)

    def verify():
        with test_session_factory() as db:
            barrier.wait(timeout=10)

            try:
                verify_customer_email(
                    db=db,
                    token=verification_token,
                )

                return "success"

            except InvalidCustomerVerificationTokenError:
                return "invalid"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    lambda _: verify(),
                    range(2),
                )
            )

        assert results.count("success") == 1
        assert results.count("invalid") == 1

        with test_session_factory() as db:
            customer_count = db.scalar(
                select(func.count())
                .select_from(Customer)
                .where(Customer.email == email)
            )

            assert customer_count == 1

            session_count = db.scalar(
                select(func.count())
                .select_from(CustomerSession)
                .join(
                    Customer,
                    Customer.id == CustomerSession.customer_id,
                )
                .where(Customer.email == email)
            )

            assert session_count == 1

    finally:
        cleanup_customer_data(test_session_factory, email)


def test_concurrent_refresh_detects_token_reuse(
    test_session_factory,
):
    email = f"refresh-concurrent-{uuid4()}@example.com"

    with test_session_factory() as db:
        _, verification_token = request_customer_email_verification(
            db=db,
            name="Concurrent Refresh Customer",
            email=email,
        )

        customer, _, original_refresh_token = verify_customer_email(
            db=db,
            token=verification_token,
        )

        customer_id = customer.id

    barrier = Barrier(2)

    def refresh():
        with test_session_factory() as db:
            barrier.wait(timeout=10)

            try:
                refresh_customer_access_token(
                    db=db,
                    raw_refresh_token=original_refresh_token,
                )

                return "success"

            except CustomerRefreshTokenReuseDetectedError:
                return "reuse"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    lambda _: refresh(),
                    range(2),
                )
            )

        assert results.count("success") == 1
        assert results.count("reuse") == 1

        with test_session_factory() as db:
            sessions = db.scalars(
                select(CustomerSession).where(
                    CustomerSession.customer_id == customer_id
                )
            ).all()

            assert len(sessions) == 2
            assert all(
                session.revoked_at is not None
                for session in sessions
            )

    finally:
        cleanup_customer_data(test_session_factory, email)
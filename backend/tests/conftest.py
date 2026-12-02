import pytest

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from fastapi.testclient import TestClient

from main import app
from app.api.routes import customer_auth as customer_auth_routes
from app.db.database import get_db
from app.db.models.base import Base
from app.db.models.user import (
    User,
    RefreshToken,
    BlacklistedToken,
    EmailVerificationToken,
)
from app.db.models.queue import (
    QueueSchedule,
    QueueTemplate,
    QueueSession,
    SessionQueue,
)
from app.db.models.business import Business
from app.db.models.customer import Customer
from app.db.models.token import Token
from app.db.models.audit import AuditLog
from settings import settings


@pytest.fixture(scope="session")
def test_engine():
    if not settings.test_database_url:
        raise RuntimeError(
            "TEST_DATABASE_URL must be configured before running tests."
        )

    database_url = make_url(settings.test_database_url)
    application_database_url = make_url(settings.database_url)

    if database_url.database != "queueless_test":
        raise RuntimeError(
            "Tests can only run against the queueless_test database."
        )

    if database_url.database == application_database_url.database:
        raise RuntimeError(
            "Test database and application database must be different."
        )

    engine = create_engine(
        settings.test_database_url,
        pool_pre_ping=True,
    )

    Base.metadata.create_all(bind=engine)

    yield engine

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def test_session_factory(test_engine):
    return sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
    )


@pytest.fixture
def db(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def customer_sent_emails(monkeypatch):
    emails = []

    def mock_send_verification_email(
        recipient_email: str,
        verification_url: str,
    ) -> str:
        emails.append({
            "recipient_email": recipient_email,
            "verification_url": verification_url,
        })

        return "test-customer-message-id"

    monkeypatch.setattr(
        customer_auth_routes,
        "send_verification_email",
        mock_send_verification_email,
    )

    return emails


@pytest.fixture
def customer_client(db, monkeypatch, customer_sent_emails):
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


@pytest.fixture(autouse=True)
def disable_session_scheduler(monkeypatch):
    monkeypatch.setattr(
        settings,
        "session_scheduler_enabled",
        False,
    )


@pytest.fixture(autouse=True)
def disable_background_services(monkeypatch):
    monkeypatch.setattr(
        settings,
        "session_scheduler_enabled",
        False,
    )

    monkeypatch.setattr(
        settings,
        "queue_realtime_enabled",
        False,
    )
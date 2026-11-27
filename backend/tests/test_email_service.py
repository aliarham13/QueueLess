import pytest

from botocore.exceptions import ClientError

import app.services.email as email_service


class FakeSESClient:
    def __init__(self):
        self.request = None

    def send_email(self, **kwargs):
        self.request = kwargs

        return {
            "MessageId": "test-message-id",
        }


def test_send_verification_email_successfully(monkeypatch):
    fake_client = FakeSESClient()

    monkeypatch.setattr(
        email_service.settings,
        "aws_region",
        "us-east-1",
    )

    monkeypatch.setattr(
        email_service.settings,
        "ses_sender_email",
        "verified@example.com",
    )

    monkeypatch.setattr(
        email_service.boto3,
        "client",
        lambda *args, **kwargs: fake_client,
    )

    message_id = email_service.send_verification_email(
        recipient_email="customer@example.com",
        verification_url="https://example.com/verify?token=test-token",
    )

    assert message_id == "test-message-id"

    assert fake_client.request["Source"] == "verified@example.com"

    assert fake_client.request["Destination"]["ToAddresses"] == [
        "customer@example.com"
    ]

    assert (
        fake_client.request["Message"]["Subject"]["Data"]
        == "Verify your QueueLess email address"
    )


def test_send_verification_email_requires_aws_region(monkeypatch):
    monkeypatch.setattr(
        email_service.settings,
        "aws_region",
        None,
    )

    with pytest.raises(email_service.EmailConfigurationError):
        email_service.send_verification_email(
            recipient_email="customer@example.com",
            verification_url="https://example.com/verify",
        )


def test_send_verification_email_handles_ses_errors(monkeypatch):
    monkeypatch.setattr(
        email_service.settings,
        "aws_region",
        "us-east-1",
    )

    monkeypatch.setattr(
        email_service.settings,
        "ses_sender_email",
        "verified@example.com",
    )

    def failing_send_email(**kwargs):
        raise ClientError(
            {
                "Error": {
                    "Code": "MessageRejected",
                    "Message": "Email address is not verified.",
                }
            },
            "SendEmail",
        )

    class FailingSESClient:
        def send_email(self, **kwargs):
            return failing_send_email(**kwargs)

    monkeypatch.setattr(
        email_service.boto3,
        "client",
        lambda *args, **kwargs: FailingSESClient(),
    )

    with pytest.raises(email_service.EmailDeliveryError):
        email_service.send_verification_email(
            recipient_email="customer@example.com",
            verification_url="https://example.com/verify",
        )
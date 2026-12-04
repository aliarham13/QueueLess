import boto3
import html

from botocore.exceptions import BotoCoreError, ClientError

from settings import settings


class EmailConfigurationError(Exception):
    pass


class EmailDeliveryError(Exception):
    pass


def send_verification_email(
    recipient_email: str,
    verification_url: str,
) -> str:

    if not settings.aws_region:
        raise EmailConfigurationError(
            "AWS_REGION is not configured."
        )

    if not settings.ses_sender_email:
        raise EmailConfigurationError(
            "SES_SENDER_EMAIL is not configured."
        )

    if not settings.aws_access_key_id:
        raise EmailConfigurationError(
            "AWS_ACCESS_KEY_ID is not configured."
        )

    if not settings.aws_secret_access_key:
        raise EmailConfigurationError(
            "AWS_SECRET_ACCESS_KEY is not configured."
        )

    safe_url = html.escape(verification_url, quote=True)

    text_body = (
        "Welcome to QueueLess!\n\n"
        "Please verify your email address by opening this link:\n\n"
        f"{verification_url}\n\n"
        "If you did not create a QueueLess account, ignore this email."
    )

    html_body = f"""
    <html>
        <body>
            <h2>Welcome to QueueLess!</h2>
            <p>Thank you for creating a QueueLess account.</p>
            <p>Please verify your email address:</p>
            <p>
                <a href="{safe_url}">Verify Email Address</a>
            </p>
            <p>
                If you did not create a QueueLess account,
                you can ignore this email.
            </p>
        </body>
    </html>
    """

    try:
        ses_client = boto3.client(
            "ses",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )

        response = ses_client.send_email(
            Source=settings.ses_sender_email,
            Destination={
                "ToAddresses": [recipient_email],
            },
            Message={
                "Subject": {
                    "Data": "Verify your QueueLess email address",
                    "Charset": "UTF-8",
                },
                "Body": {
                    "Text": {
                        "Data": text_body,
                        "Charset": "UTF-8",
                    },
                    "Html": {
                        "Data": html_body,
                        "Charset": "UTF-8",
                    },
                },
            },
        )

        return response["MessageId"]

    except (BotoCoreError, ClientError) as error:
        raise EmailDeliveryError(
            "Unable to send the verification email."
        ) from error

def send_password_reset_email(
    recipient_email: str,
    reset_url: str,
) -> str:

    if not settings.aws_region:
        raise EmailConfigurationError(
            "AWS_REGION is not configured."
        )

    if not settings.ses_sender_email:
        raise EmailConfigurationError(
            "SES_SENDER_EMAIL is not configured."
        )

    if not settings.aws_access_key_id:
        raise EmailConfigurationError(
            "AWS_ACCESS_KEY_ID is not configured."
        )

    if not settings.aws_secret_access_key:
        raise EmailConfigurationError(
            "AWS_SECRET_ACCESS_KEY is not configured."
        )

    safe_url = html.escape(reset_url, quote=True)

    text_body = (
        "We received a request to reset your QueueLess password.\n\n"
        "Open the following link to choose a new password:\n\n"
        f"{reset_url}\n\n"
        "This link expires in "
        f"{settings.password_reset_expire_minutes} minutes.\n\n"
        "If you did not request a password reset, ignore this email."
    )

    html_body = f"""
    <html>
        <body>
            <h2>Reset your QueueLess password</h2>
            <p>
                We received a request to reset your QueueLess password.
            </p>
            <p>
                <a href="{safe_url}">Reset Password</a>
            </p>
            <p>
                This link expires in
                {settings.password_reset_expire_minutes} minutes.
            </p>
            <p>
                If you did not request this change,
                you can safely ignore this email.
            </p>
        </body>
    </html>
    """

    try:
        ses_client = boto3.client(
            "ses",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )

        response = ses_client.send_email(
            Source=settings.ses_sender_email,
            Destination={
                "ToAddresses": [recipient_email],
            },
            Message={
                "Subject": {
                    "Data": "Reset your QueueLess password",
                    "Charset": "UTF-8",
                },
                "Body": {
                    "Text": {
                        "Data": text_body,
                        "Charset": "UTF-8",
                    },
                    "Html": {
                        "Data": html_body,
                        "Charset": "UTF-8",
                    },
                },
            },
        )

        return response["MessageId"]

    except (BotoCoreError, ClientError) as error:
        raise EmailDeliveryError(
            "Unable to send the password reset email."
        ) from error
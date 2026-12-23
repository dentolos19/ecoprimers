"""Emails sent through Resend."""

import os

import resend
from markupsafe import escape
from resend.exceptions import ResendError
from resend.http_client_requests import RequestsClient

from lib.log import log_error

resend.default_http_client = RequestsClient(timeout=10)


def send(recipient: str, subject: str, html: str) -> bool:
    """Sends an email and returns whether Resend accepted it."""
    resend.api_key = os.environ.get("RESEND_API_KEY")
    address = os.environ.get("RESEND_FROM_EMAIL")
    name = os.environ.get("RESEND_FROM_NAME")
    if not resend.api_key or not address:
        log_error("email_not_configured")
        return False
    try:
        resend.Emails.send(
            {
                "from": f"{name} <{address}>" if name else address,
                "to": [recipient],
                "subject": subject,
                "html": html,
            }
        )
    except ResendError as error:
        log_error("email_failed", error)
        return False
    return True


def send_welcome(recipient: str) -> bool:
    return send(
        recipient,
        "Welcome to Eco Primers!",
        "<p><strong>Thank you for signing up for Eco Primers. We are excited to have you on board!</strong></p>",
    )


def send_password_reset(recipient: str, link: str) -> bool:
    return send(
        recipient,
        "Reset Your Eco Primers Password",
        f'<p>Someone asked to reset the password of this Eco Primers account.</p>\n<p><a href="{escape(link)}">Reset Password</a></p>\n'
        "<p>The link works once and expires in an hour. If you did not ask for it, ignore this email.</p>",
    )

"""Outbound email (SMTP) for verification and password-reset codes.

Uses the standard library only — no new dependency for what is a handful of
short messages a day.

Two deliberate choices:

* **Failure is reported, never silent.** ``send_email`` returns a bool and logs
  the reason. Callers decide what to do: the forgot-password flow swallows the
  failure (telling an anonymous caller that an address is unknown would let
  anyone probe which emails exist), while an admin performing an action gets the
  error surfaced, because they are waiting for a code that will never arrive.
* **A short timeout.** An unreachable SMTP host must not hold a request open;
  10 s is long enough for Gmail and short enough not to look like a hang.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import get_settings

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10


def email_configured() -> bool:
    """True when enough SMTP settings are present to attempt a send."""
    s = get_settings()
    return bool(s.smtp_host and s.smtp_user and s.smtp_password)


def send_email(to: str, subject: str, body: str) -> bool:
    """Send one plain-text message. Returns True on success.

    Never raises: every failure path logs and returns False, so a mail outage
    degrades the feature rather than turning into a 500.
    """
    settings = get_settings()
    if not email_configured():
        logger.warning("Email not sent to %s — SMTP is not configured (%s)", to, subject)
        return False

    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        if settings.smtp_ssl:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS, context=context
            ) as server:
                server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(message)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS) as server:
                server.starttls(context=ssl.create_default_context())
                server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(message)
    except Exception as exc:  # noqa: BLE001 — smtplib raises a wide family
        logger.error("Email to %s failed (%s): %s", to, type(exc).__name__, exc)
        return False

    logger.info("Email sent to %s: %s", to, subject)
    return True


# ---------------------------------------------------------------- templates
# Plain text on purpose: these are read on a phone, often on the shop floor,
# and a code must be readable without rendering HTML.

def send_password_reset(to: str, full_name: str, code: str, minutes: int) -> bool:
    return send_email(
        to,
        "Your password reset code",
        f"Hello {full_name},\n\n"
        f"Your password reset code is:\n\n    {code}\n\n"
        f"It expires in {minutes} minutes and can be used once.\n\n"
        "If you did not request this, you can ignore this message — your\n"
        "password has not changed.\n",
    )


def send_email_verification(to: str, full_name: str, code: str, minutes: int) -> bool:
    return send_email(
        to,
        "Verify your email address",
        f"Hello {full_name},\n\n"
        f"Your email verification code is:\n\n    {code}\n\n"
        f"It expires in {minutes} minutes.\n\n"
        "You can keep using the platform while your address is unverified;\n"
        "verifying simply confirms we can reach you.\n",
    )


def send_new_account(to: str, full_name: str, password: str, code: str, minutes: int) -> bool:
    return send_email(
        to,
        "Your maintenance platform account",
        f"Hello {full_name},\n\n"
        "An account has been created for you on the maintenance platform.\n\n"
        f"    Email:    {to}\n"
        f"    Password: {password}\n\n"
        "Please change this password after your first sign-in (Profile).\n\n"
        f"To verify your email address, use this code:\n\n    {code}\n\n"
        f"The verification code expires in {minutes} minutes.\n",
    )


def send_deactivation_code(to: str, admin_name: str, target_name: str, code: str, minutes: int) -> bool:
    return send_email(
        to,
        "Confirmation code — deactivate a user",
        f"Hello {admin_name},\n\n"
        f"You asked to deactivate the account of {target_name}.\n\n"
        f"Your confirmation code is:\n\n    {code}\n\n"
        f"It expires in {minutes} minutes.\n\n"
        "Deactivating keeps every intervention this person recorded — their\n"
        "history stays intact and the account can be reactivated at any time.\n\n"
        "If you did not request this, ignore this message; nothing has changed.\n",
    )

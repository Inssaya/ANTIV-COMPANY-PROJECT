# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Outbound email for verification and password-reset codes.

TWO TRANSPORTS, because one of them cannot work everywhere
----------------------------------------------------------
SMTP is the obvious choice and works fine on a plant server or in local Docker.
It does **not** work on most managed hosting: Render, Heroku, Fly and others
null-route outbound ports 25/465/587 so their address ranges cannot be used to
send spam. The symptom is unmistakable and worth recognising:

    [Errno 101] Network is unreachable

That is ENETUNREACH — *no route to the destination*. It is not a credentials
problem and not a firewall drop: a dropped packet gives ETIMEDOUT (110) after a
delay, a rejected one gives ECONNREFUSED (111). An immediate "unreachable"
means the port is unroutable from that host, and no SMTP setting will change it.

So `EMAIL_PROVIDER` selects the transport:

    smtp                     the default; for on-premise and local Docker
    resend | brevo | sendgrid  HTTPS APIs on port 443, which is never blocked

Provider-neutral on purpose, matching how the LLM endpoint is configured: moving
between them is an environment change, never a code change.

Failure is reported, never silent. `send_email` returns a bool and logs the
reason. Callers decide what to do with that.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

import httpx

from .config import get_settings

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 15

# Where each HTTPS provider accepts a message, and how it authenticates.
_HTTP_PROVIDERS = {
    "resend": "https://api.resend.com/emails",
    "brevo": "https://api.brevo.com/v3/smtp/email",
    "sendgrid": "https://api.sendgrid.com/v3/mail/send",
}


# Providers that will only send from an address on a DOMAIN YOU OWN and have
# verified by DNS. A free-mail sender (gmail.com, outlook.com, ...) is rejected
# by them no matter how valid the API key is — the failure arrives as a 403 at
# send time, long after configuration looks complete.
_DOMAIN_ONLY_PROVIDERS = {"resend"}

# Providers offering "single sender verification": you confirm ONE individual
# address by clicking a link sent to it, no DNS and no domain required. This is
# what makes them the workable choice when the sender is a personal address.
_SINGLE_SENDER_PROVIDERS = ("brevo", "sendgrid")

_FREE_MAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
    "yahoo.com", "yahoo.fr", "icloud.com", "protonmail.com", "proton.me", "aol.com",
}


def _provider() -> str:
    return (get_settings().email_provider or "smtp").strip().lower()


def _sender_domain(address: str) -> str:
    _, _, domain = address.partition("@")
    return domain.strip().lower()


def email_configured() -> bool:
    """True when the selected transport has everything it needs."""
    s = get_settings()
    provider = _provider()
    if provider in _HTTP_PROVIDERS:
        return bool(s.email_api_key and (s.smtp_from or s.smtp_user))
    return bool(s.smtp_host and s.smtp_user and s.smtp_password)


def configuration_hint() -> str:
    """One line explaining what is missing, for the admin diagnostics view."""
    s = get_settings()
    provider = _provider()
    if provider in _HTTP_PROVIDERS:
        if not s.email_api_key:
            return f"EMAIL_PROVIDER={provider} needs EMAIL_API_KEY."
        sender = _sender()
        if not sender:
            return "Set SMTP_FROM to the verified sender address."
        # Catch the mismatch that otherwise only shows up as a 403 at send
        # time, once everything looks correctly configured.
        if provider in _DOMAIN_ONLY_PROVIDERS and _sender_domain(sender) in _FREE_MAIL_DOMAINS:
            return (
                f"{provider} only sends from a domain you own and have verified by DNS, so "
                f"the sender {sender} will be rejected. With a personal address use "
                f"{' or '.join(_SINGLE_SENDER_PROVIDERS)} instead — both let you verify a "
                "single address by clicking a link, with no domain required."
            )
        return f"Sending over HTTPS via {provider}, from {sender}."
    if provider != "smtp":
        return f"Unknown EMAIL_PROVIDER '{provider}'. Use smtp, {', '.join(_HTTP_PROVIDERS)}."
    if not (s.smtp_host and s.smtp_user and s.smtp_password):
        return "SMTP_HOST, SMTP_USER and SMTP_PASSWORD are required for EMAIL_PROVIDER=smtp."
    return f"Sending over SMTP via {s.smtp_host}:{s.smtp_port}."


def _sender() -> str:
    s = get_settings()
    return s.smtp_from or s.smtp_user


def _send_via_http(provider: str, to: str, subject: str, body: str) -> tuple[bool, str]:
    """POST the message to a provider's HTTPS API. Returns (ok, detail)."""
    settings = get_settings()
    url = _HTTP_PROVIDERS[provider]
    sender = _sender()

    if provider == "resend":
        headers = {"Authorization": f"Bearer {settings.email_api_key}"}
        payload = {"from": sender, "to": [to], "subject": subject, "text": body}
    elif provider == "brevo":
        headers = {"api-key": settings.email_api_key, "accept": "application/json"}
        payload = {
            "sender": {"email": sender},
            "to": [{"email": to}],
            "subject": subject,
            "textContent": body,
        }
    else:  # sendgrid
        headers = {"Authorization": f"Bearer {settings.email_api_key}"}
        payload = {
            "personalizations": [{"to": [{"email": to}]}],
            "from": {"email": sender},
            "subject": subject,
            "content": [{"type": "text/plain", "value": body}],
        }

    response = httpx.post(url, json=payload, headers=headers, timeout=TIMEOUT_SECONDS)
    if response.status_code >= 300:
        # The provider's own message is far more useful than a status code:
        # it names the unverified sender, the invalid key, the exceeded quota.
        return False, f"{provider} returned {response.status_code}: {response.text[:300]}"
    return True, f"accepted by {provider}"


def _send_via_smtp(to: str, subject: str, body: str) -> tuple[bool, str]:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = _sender()
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    if settings.smtp_ssl:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=TIMEOUT_SECONDS,
            context=ssl.create_default_context(),
        ) as server:
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    return True, f"accepted by {settings.smtp_host}"


def send_email_detailed(to: str, subject: str, body: str) -> tuple[bool, str]:
    """Send one plain-text message, returning (ok, human-readable detail).

    Never raises: a mail outage degrades the feature instead of turning into a
    500 for whoever triggered it.
    """
    if not email_configured():
        detail = configuration_hint()
        logger.warning("Email not sent to %s — %s", to, detail)
        return False, detail

    provider = _provider()
    try:
        if provider in _HTTP_PROVIDERS:
            ok, detail = _send_via_http(provider, to, subject, body)
        elif provider == "smtp":
            ok, detail = _send_via_smtp(to, subject, body)
        else:
            return False, configuration_hint()
    except OSError as exc:
        # ENETUNREACH here almost always means the host blocks outbound SMTP.
        # Saying so turns a mystifying errno into an actionable instruction.
        if getattr(exc, "errno", None) == 101:
            sender = _sender()
            # Recommend by sender type: suggesting a domain-only provider to
            # somebody sending from a personal address just moves the failure
            # from errno 101 to a 403 two configuration steps later.
            if _sender_domain(sender) in _FREE_MAIL_DOMAINS:
                advice = (
                    f"Set EMAIL_PROVIDER to {' or '.join(_SINGLE_SENDER_PROVIDERS)} and "
                    f"EMAIL_API_KEY. Those verify a single address, so the sender {sender} "
                    "can be used as-is; resend would reject it because it requires a domain "
                    "you own."
                )
            else:
                advice = (
                    f"Set EMAIL_PROVIDER to one of {', '.join(_HTTP_PROVIDERS)} and "
                    "EMAIL_API_KEY."
                )
            detail = (
                "The server has no route to the SMTP port (errno 101). Managed hosts such as "
                f"Render block outbound ports 25/465/587, so SMTP cannot work there. {advice}"
            )
        else:
            detail = f"{type(exc).__name__}: {exc}"
        logger.error("Email to %s failed — %s", to, detail)
        return False, detail
    except Exception as exc:  # noqa: BLE001 — smtplib and httpx raise wide families
        detail = f"{type(exc).__name__}: {exc}"
        logger.error("Email to %s failed — %s", to, detail)
        return False, detail

    if ok:
        logger.info("Email sent to %s (%s): %s", to, detail, subject)
    else:
        logger.error("Email to %s failed — %s", to, detail)
    return ok, detail


def send_email(to: str, subject: str, body: str) -> bool:
    """Backwards-compatible wrapper: just whether it worked."""
    ok, _detail = send_email_detailed(to, subject, body)
    return ok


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

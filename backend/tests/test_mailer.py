# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Transport selection, and turning a bare errno into an actionable message.

The bug these guard against was found in production: SMTP on Render fails with
"[Errno 101] Network is unreachable" because the platform null-routes outbound
ports 25/465/587. The credentials were correct; the port was simply not
reachable. A log line reading only `OSError` sent us looking at the password.
"""
import pytest

from app import mailer
from app.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """Settings are @lru_cache'd; each test needs its own view of the env."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _configure(monkeypatch, **env):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()


# ------------------------------------------------------------ configuration

def test_smtp_needs_host_user_and_password(monkeypatch):
    _configure(monkeypatch, EMAIL_PROVIDER="smtp", SMTP_HOST="smtp.gmail.com", SMTP_USER="", SMTP_PASSWORD="")
    assert mailer.email_configured() is False
    assert "SMTP_HOST" in mailer.configuration_hint()

    _configure(monkeypatch, SMTP_USER="me@example.com", SMTP_PASSWORD="app-password")
    assert mailer.email_configured() is True


def test_http_provider_needs_a_key_not_smtp_credentials(monkeypatch):
    """The whole point of switching provider is that SMTP settings are unusable
    on that host, so they must not be required."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="resend",
        SMTP_HOST="",
        SMTP_USER="",
        SMTP_PASSWORD="",
        SMTP_FROM="alerts@example.com",
        EMAIL_API_KEY="re_test_key",
    )
    assert mailer.email_configured() is True
    assert "resend" in mailer.configuration_hint()


def test_http_provider_without_a_key_says_what_is_missing(monkeypatch):
    _configure(monkeypatch, EMAIL_PROVIDER="brevo", EMAIL_API_KEY="", SMTP_FROM="alerts@example.com")
    assert mailer.email_configured() is False
    assert "EMAIL_API_KEY" in mailer.configuration_hint()


def test_resend_with_a_personal_sender_is_caught_before_it_fails_at_send_time(monkeypatch):
    """Resend only sends from a domain you own. Configured with a gmail sender
    it looks complete and then 403s on the first real send — so the mismatch
    has to be reported by the configuration check, not discovered later."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="resend",
        EMAIL_API_KEY="re_test_key",
        SMTP_FROM="someone@gmail.com",
    )
    hint = mailer.configuration_hint()
    assert "brevo" in hint and "sendgrid" in hint
    assert "domain" in hint.lower()


def test_brevo_with_a_personal_sender_is_not_warned_about(monkeypatch):
    """The counter-case: Brevo verifies a single address, so a gmail sender is
    exactly right there. A warning here would send the user away from the one
    provider that actually suits them."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="brevo",
        EMAIL_API_KEY="xkeysib-test",
        SMTP_FROM="someone@gmail.com",
    )
    hint = mailer.configuration_hint()
    assert "brevo" in hint
    assert "reject" not in hint.lower()


def test_resend_with_a_company_domain_is_not_warned_about(monkeypatch):
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="resend",
        EMAIL_API_KEY="re_test_key",
        SMTP_FROM="alerts@aptiv.example",
    )
    hint = mailer.configuration_hint()
    assert "reject" not in hint.lower()


@pytest.mark.parametrize("provider", ["brevo", "sendgrid", "resend"])
def test_a_corporate_sender_is_accepted_by_every_provider(monkeypatch, provider):
    """A company domain is not free-mail, so none of the three is ruled out on
    sender grounds. Which one is usable then depends on DNS access, not on this
    check — see the corporate-domain note in .env.example."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER=provider,
        EMAIL_API_KEY="test-key",
        SMTP_FROM="maintenance@aptiv.com",
    )
    assert mailer.email_configured() is True
    hint = mailer.configuration_hint()
    assert "reject" not in hint.lower()
    assert "maintenance@aptiv.com" in hint


def test_blocked_smtp_recommends_a_provider_that_accepts_the_actual_sender(monkeypatch):
    """errno 101 with a personal sender must point at brevo/sendgrid. Naming
    resend would move the failure from 'no route' to a 403, two steps later."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="smtp",
        SMTP_HOST="smtp.gmail.com",
        SMTP_USER="me@gmail.com",
        SMTP_PASSWORD="app-password",
        SMTP_FROM="me@gmail.com",
    )

    def blocked(*_args, **_kwargs):
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(mailer, "_send_via_smtp", blocked)

    ok, detail = mailer.send_email_detailed("someone@example.com", "Subject", "Body")
    assert ok is False
    assert "101" in detail
    assert "brevo" in detail and "sendgrid" in detail
    # Must not be recommended for a gmail sender.
    assert "resend would reject" in detail


def test_an_unknown_provider_is_named_rather_than_silently_ignored(monkeypatch):
    _configure(monkeypatch, EMAIL_PROVIDER="mailchimp", SMTP_HOST="", SMTP_USER="", SMTP_PASSWORD="")
    hint = mailer.configuration_hint()
    assert "mailchimp" in hint and "smtp" in hint


# ------------------------------------------------------------- diagnostics

def test_network_unreachable_explains_the_real_cause(monkeypatch):
    """errno 101 on an SMTP port means the host blocks it. Saying so turns a
    dead end into an instruction."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="smtp",
        SMTP_HOST="smtp.gmail.com",
        SMTP_USER="me@example.com",
        SMTP_PASSWORD="app-password",
    )

    def blocked(*_args, **_kwargs):
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(mailer, "_send_via_smtp", blocked)

    ok, detail = mailer.send_email_detailed("someone@example.com", "Subject", "Body")
    assert ok is False
    assert "101" in detail
    assert "resend" in detail          # names the way out
    assert "EMAIL_API_KEY" in detail


def test_other_os_errors_are_not_misdiagnosed_as_a_blocked_port(monkeypatch):
    """A timeout is a different fault and must not be reported as one."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="smtp",
        SMTP_HOST="smtp.gmail.com",
        SMTP_USER="me@example.com",
        SMTP_PASSWORD="app-password",
    )

    def timed_out(*_args, **_kwargs):
        raise OSError(110, "Connection timed out")

    monkeypatch.setattr(mailer, "_send_via_smtp", timed_out)

    ok, detail = mailer.send_email_detailed("someone@example.com", "Subject", "Body")
    assert ok is False
    assert "timed out" in detail.lower()
    assert "resend" not in detail


def test_a_provider_rejection_is_passed_through_verbatim(monkeypatch):
    """The provider's own text names the unverified sender or the bad key —
    far more useful than 'send failed'."""
    _configure(
        monkeypatch,
        EMAIL_PROVIDER="resend",
        SMTP_FROM="alerts@example.com",
        EMAIL_API_KEY="re_bad_key",
    )

    class Response:
        status_code = 403
        text = '{"message":"The from address is not verified"}'

    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: Response())

    ok, detail = mailer.send_email_detailed("someone@example.com", "Subject", "Body")
    assert ok is False
    assert "not verified" in detail


def test_unconfigured_email_does_not_raise(monkeypatch):
    """A mail outage degrades the feature; it never becomes a 500 for whoever
    happened to trigger it."""
    _configure(monkeypatch, EMAIL_PROVIDER="smtp", SMTP_HOST="", SMTP_USER="", SMTP_PASSWORD="")
    ok, detail = mailer.send_email_detailed("someone@example.com", "Subject", "Body")
    assert ok is False
    assert detail

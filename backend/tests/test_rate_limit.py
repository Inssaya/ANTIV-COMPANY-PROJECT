# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Rate limiting on the endpoints worth abusing.

The point of these tests is not that a counter counts — it is that the three
specific abuses the limiter exists to stop actually stop: password brute force,
account enumeration through the recovery endpoint, and inbox bombing.
"""
import pytest

from app import mailer
from app.ratelimit import (
    FORGOT_PER_EMAIL,
    FORGOT_PER_IP,
    LOGIN_PER_EMAIL,
    LOGIN_PER_IP,
    Rule,
    SlidingWindow,
    limiter,
)
from app.security import create_access_token, hash_password
from app.models import User, UserRole


@pytest.fixture()
def sent(monkeypatch) -> list[dict]:
    captured: list[dict] = []

    def fake_send(to, subject, body):
        captured.append({"to": to, "subject": subject, "body": body})
        return True

    monkeypatch.setattr(mailer, "send_email", fake_send)
    monkeypatch.setattr(mailer, "send_email_detailed",
                        lambda to, subject, body: (fake_send(to, subject, body), "captured"))
    monkeypatch.setattr(mailer, "email_configured", lambda: True)
    return captured


# --------------------------------------------------------- the window itself

def test_window_allows_up_to_the_limit_then_refuses():
    window = SlidingWindow()
    rule = Rule(times=3, seconds=60)
    assert [window.check("k", rule) for _ in range(3)] == [None, None, None]
    retry = window.check("k", rule)
    assert retry is not None and retry > 0


def test_keys_are_independent():
    """One caller hitting the limit must not lock out everybody else."""
    window = SlidingWindow()
    rule = Rule(times=1, seconds=60)
    assert window.check("a", rule) is None
    assert window.check("a", rule) is not None   # a is done
    assert window.check("b", rule) is None       # b is unaffected


def test_window_slides(monkeypatch):
    """Old hits fall out, so a limit is a rate and not a lifetime quota."""
    import app.ratelimit as rl

    now = [1000.0]
    monkeypatch.setattr(rl.time, "monotonic", lambda: now[0])
    window = rl.SlidingWindow()
    rule = rl.Rule(times=2, seconds=60)

    assert window.check("k", rule) is None
    assert window.check("k", rule) is None
    assert window.check("k", rule) is not None   # limit reached

    now[0] += 61                                  # the window rolls past both
    assert window.check("k", rule) is None


def test_idle_keys_are_swept_so_memory_cannot_grow_without_bound(monkeypatch):
    """A scan from thousands of addresses must not retain a key each."""
    import app.ratelimit as rl

    now = [1000.0]
    monkeypatch.setattr(rl.time, "monotonic", lambda: now[0])
    window = rl.SlidingWindow()
    rule = rl.Rule(times=5, seconds=60)

    for i in range(500):
        window.check(f"ip-{i}", rule)
    assert len(window._hits) == 500

    now[0] += 7200            # two hours later, all of it is stale
    window.check("fresh", rule)   # any call triggers the sweep
    assert len(window._hits) == 1


# ------------------------------------------------------------- brute force

def test_login_brute_force_is_stopped(client, technician):
    """Wrong passwords are refused 401 until the limit, then 429 — so guessing
    cannot continue regardless of how many passwords remain."""
    codes = []
    for _ in range(LOGIN_PER_IP.times + 3):
        res = client.post(
            "/api/auth/login", json={"email": technician.email, "password": "wrong-guess"}
        )
        codes.append(res.status_code)

    assert codes[0] == 401, "the first attempt should be a normal rejection"
    assert 429 in codes, "guessing must eventually be throttled"
    assert codes[-1] == 429, "and stay throttled"


def test_throttled_login_says_when_to_retry(client, technician):
    for _ in range(LOGIN_PER_IP.times + 1):
        res = client.post("/api/auth/login", json={"email": technician.email, "password": "x"})
    assert res.status_code == 429
    # Without Retry-After a 429 is just a refusal; with it, a client can wait.
    assert int(res.headers["Retry-After"]) > 0


def test_correct_password_is_still_refused_once_throttled(client, technician):
    """The limit must not be bypassable by finally guessing right — otherwise
    it only slows an attacker down until the moment it matters."""
    for _ in range(LOGIN_PER_IP.times):
        client.post("/api/auth/login", json={"email": technician.email, "password": "wrong"})

    res = client.post("/api/auth/login", json={"email": technician.email, "password": "secret1"})
    assert res.status_code == 429


def test_per_account_limit_is_lower_than_per_ip(client, technician):
    """A botnet spreads across addresses but still names one account, so the
    per-email rule has to bite before the per-IP one could."""
    assert LOGIN_PER_EMAIL.times < LOGIN_PER_IP.times


# ------------------------------------------------------ account enumeration

def test_enumeration_through_forgot_password_is_bounded(client, sent):
    """/forgot-password answers 404 for unknown addresses on purpose, which
    makes it an oracle for "does this person work here". The per-IP limit is
    what stops a list being walked."""
    codes = []
    for i in range(FORGOT_PER_IP.times + 3):
        res = client.post("/api/auth/forgot-password", json={"email": f"probe{i}@test.com"})
        codes.append(res.status_code)

    assert codes[0] == 404, "an unknown address is still reported plainly"
    assert codes[-1] == 429, "but not indefinitely"
    # The number of addresses that could be probed is exactly the limit.
    assert codes.count(404) == FORGOT_PER_IP.times


def test_inbox_bombing_one_person_is_stopped(client, technician, sent, monkeypatch):
    """The per-address rule is separate from the per-IP one: without it, a real
    account could be used to flood one person's inbox from many machines."""
    # Isolate the per-email rule by making the per-IP allowance effectively
    # unlimited, so this asserts the rule under test and not its neighbour.
    monkeypatch.setattr("app.routers.auth.FORGOT_PER_IP", Rule(1000, 900))

    for _ in range(FORGOT_PER_EMAIL.times):
        assert client.post(
            "/api/auth/forgot-password", json={"email": technician.email}
        ).status_code == 200

    res = client.post("/api/auth/forgot-password", json={"email": technician.email})
    assert res.status_code == 429
    assert len(sent) == FORGOT_PER_EMAIL.times, "no further mail was sent"


def test_the_address_is_normalised_before_counting(client, technician, sent, monkeypatch):
    """Otherwise TECH@x.com and tech@x.com are separate buckets and the
    per-address limit is trivially escaped by changing capitalisation."""
    monkeypatch.setattr("app.routers.auth.FORGOT_PER_IP", Rule(1000, 900))

    variants = [technician.email, technician.email.upper(), technician.email.title()]
    codes = [
        client.post("/api/auth/forgot-password", json={"email": v}).status_code
        for v in variants * 2
    ]
    assert 429 in codes


# ---------------------------------------------------------- proxy handling

def test_client_ip_ignores_forwarded_header_when_no_proxy_is_configured(monkeypatch):
    """Default deployment is on-premise with no proxy. Honouring a
    caller-supplied header there would let anyone reset their own limit."""
    from app import ratelimit

    monkeypatch.setattr(ratelimit, "get_settings", lambda: _Settings(trusted_proxy_count=0))
    request = _FakeRequest(peer="10.0.0.9", forwarded="1.2.3.4")
    assert ratelimit.client_ip(request) == "10.0.0.9"


def test_client_ip_takes_the_entry_the_trusted_proxy_appended(monkeypatch):
    """With one proxy in front, the real client is the RIGHTMOST entry: each
    proxy appends what it saw, so anything further left came from the caller
    and can be forged."""
    from app import ratelimit

    monkeypatch.setattr(ratelimit, "get_settings", lambda: _Settings(trusted_proxy_count=1))
    # An attacker prepends a fake address; the proxy appends their real one.
    request = _FakeRequest(peer="172.16.0.1", forwarded="9.9.9.9, 203.0.113.7")
    assert ratelimit.client_ip(request) == "203.0.113.7"


def test_spoofed_forwarded_header_cannot_escape_the_limit(client, technician):
    """The end-to-end version of the above: varying X-Forwarded-For on every
    request must not hand the caller a fresh bucket each time."""
    codes = []
    for i in range(LOGIN_PER_IP.times + 3):
        res = client.post(
            "/api/auth/login",
            json={"email": technician.email, "password": "wrong"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        )
        codes.append(res.status_code)
    assert codes[-1] == 429


class _Settings:
    def __init__(self, trusted_proxy_count: int):
        self.trusted_proxy_count = trusted_proxy_count
        self.rate_limit_enabled = True


class _FakeRequest:
    def __init__(self, peer: str, forwarded: str | None):
        self.headers = {"x-forwarded-for": forwarded} if forwarded else {}
        self.client = type("C", (), {"host": peer})()


# ------------------------------------------------------------- opt-out

def test_limiting_can_be_switched_off(client, technician, monkeypatch):
    """An on-premise operator who does not want it must be able to disable it
    without editing code."""
    from app import ratelimit

    monkeypatch.setattr(ratelimit, "get_settings", lambda: _Settings2())
    codes = [
        client.post(
            "/api/auth/login", json={"email": technician.email, "password": "wrong"}
        ).status_code
        for _ in range(LOGIN_PER_IP.times + 3)
    ]
    assert 429 not in codes


class _Settings2:
    rate_limit_enabled = False
    trusted_proxy_count = 0

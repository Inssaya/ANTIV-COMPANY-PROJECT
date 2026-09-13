# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Wait for the database before migrating, and explain it when it never comes.

Run by the container entrypoint as `python -m app.dbwait [timeout]`.

Connection failures split into two kinds, and treating them alike is what made
deploys confusing:

* TRANSIENT — Postgres is still booting, the managed instance is waking, the
  network blipped. Retrying works, so we retry until the timeout.
* PERMANENT — the credentials, host or database name are wrong. No amount of
  retrying fixes that, so we stop at the first one and print what to check
  instead of burning the timeout and then dumping a 60-line SQLAlchemy stack
  the deploy log truncates anyway.
"""
from __future__ import annotations

import sys
import time

from sqlalchemy import create_engine, text

from .config import get_settings

DEFAULT_TIMEOUT = 90.0

# Matched against the lowercased driver error: any one needle in a group is
# enough. Several spellings per group on purpose — Supavisor reports the same
# condition as "Tenant or user not found" in its docs but sends
# "(ENOTFOUND) tenant/user <name> not found" on the wire.
PERMANENT_ERRORS: list[tuple[tuple[str, ...], str]] = [
    (
        ("tenant or user not found", "tenant/user", "(enotfound)"),
        "Supabase's connection pooler does not recognize this project.\n"
        "  - The pooler user must be `postgres.<project-ref>` (the direct-connection\n"
        "    host db.<project-ref>.supabase.co takes a plain `postgres` user instead —\n"
        "    the two cannot be mixed).\n"
        "  - The pooler hostname must be the one the Supabase dashboard shows for THIS\n"
        "    project, region and cluster number included: aws-0-... and aws-1-... in the\n"
        "    same region are different clusters, and a project on one is unknown to the\n"
        "    other. Copy the string from Project Settings -> Database -> Connection\n"
        "    string -> URI rather than editing an older one by hand.\n"
        "  - A paused or deleted project is also unknown to the pooler. Free-tier\n"
        "    projects pause after a period of inactivity; resume it in the dashboard.",
    ),
    (
        ("password authentication failed",),
        "The host and user are right but the password is not. Reset it under\n"
        "  Project Settings -> Database and paste the new URI whole. If the password\n"
        "  contains @ : / ? # or %, it must be percent-encoded inside the URL\n"
        "  (# becomes %23, @ becomes %40).",
    ),
    (
        ("does not exist",),
        "The server answered but the database or role in DATABASE_URL is not there.\n"
        "  Check the last path segment (the database name) and the user.",
    ),
    (
        ("no pg_hba.conf entry",),
        "The server refused this client. On a managed database this usually means\n"
        "  SSL is required — append ?sslmode=require to DATABASE_URL — or the\n"
        "  deployment's IP is not allowed through.",
    ),
]


def classify(error_text: str) -> str | None:
    """Return the operator-facing hint for a permanent failure, else None.

    None means "could just be slow" — the caller keeps retrying.
    """
    lowered = error_text.lower()
    for needles, hint in PERMANENT_ERRORS:
        if any(needle in lowered for needle in needles):
            return hint
    return None


def wait_for_database(timeout: float = DEFAULT_TIMEOUT) -> None:
    """Block until the database answers SELECT 1, or raise SystemExit(1).

    Deliberately goes through SQLAlchemy and the app's own DATABASE_URL rather
    than pg_isready: a wrong host, user or database then surfaces here, at
    deploy time, instead of looking healthy and failing on the first request.
    """
    settings = get_settings()
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    deadline = time.monotonic() + timeout

    while True:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            print("entrypoint: database is up.")
            return
        except Exception as exc:
            detail = str(exc)
            hint = classify(detail)
            if hint is not None:
                _fail("the database rejected this configuration", detail, hint)
            if time.monotonic() >= deadline:
                _fail(
                    f"no answer from the database after {timeout:.0f}s",
                    detail,
                    "The server never accepted a connection. Check that the database is\n"
                    "  running and reachable from this service, and that DATABASE_URL points\n"
                    "  at it. Raise DB_WAIT_TIMEOUT if this instance is simply slow to boot.",
                )
            time.sleep(2)


def _fail(headline: str, detail: str, hint: str) -> None:
    # One block, stderr, no traceback: this is read in a deploy log, often on a
    # phone, by someone who needs the next action rather than the call stack.
    print(
        f"\nentrypoint: startup aborted — {headline}.\n\n"
        f"  {detail.strip().splitlines()[0]}\n\n"
        f"  {hint}\n",
        file=sys.stderr,
    )
    raise SystemExit(1)


def main() -> None:
    # An unset DB_WAIT_TIMEOUT reaches us as an empty argument, not as no
    # argument at all: `python -m app.dbwait ""`. Fall back rather than die on
    # the float() — refusing to start over a missing tuning knob would be the
    # same over-strictness this whole script exists to undo.
    raw = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    try:
        timeout = float(raw) if raw else DEFAULT_TIMEOUT
    except ValueError:
        print(
            f"entrypoint: ignoring unreadable DB_WAIT_TIMEOUT {raw!r}, "
            f"using {DEFAULT_TIMEOUT:.0f}s.",
            file=sys.stderr,
        )
        timeout = DEFAULT_TIMEOUT
    print(f"entrypoint: waiting for the database (up to {timeout:.0f}s)...")
    wait_for_database(timeout)


if __name__ == "__main__":
    main()

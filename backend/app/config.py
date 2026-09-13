# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Application settings, loaded from environment variables (see .env.example)."""
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Managed hosts (Render, Heroku, Fly, Railway) hand out the connection
    # string as `postgres://...`, which SQLAlchemy 2 refuses with
    # "Can't load plugin: sqlalchemy.dialects:postgres". Pasting the platform's
    # value verbatim then killed the container on every boot — `alembic upgrade
    # head` aborted before the first migration and the entrypoint exited 1. The
    # validator below rewrites the scheme, so any of these forms works:
    #   postgres://  postgresql://  postgresql+psycopg2://
    database_url: str = "postgresql+psycopg2://maintenance:maintenance@db:5432/maintenance"
    jwt_secret: str = "dev-secret-do-not-use-in-production"
    jwt_expire: int = 720  # minutes; long-lived so technicians stay logged in a full shift
    admin_email: str = "admin@local"
    admin_password: str = "admin"
    admin_full_name: str = "Administrator"
    local_timezone: str = "UTC"
    kpi_refresh_minutes: int = 15
    # Fill an EMPTY database with demo data (2 plants, 20 machines, ~1500
    # interventions) on startup. Off by default: on a production instance this
    # would silently mix fake interventions into the real KPIs. Set true only
    # on a demo/dev deployment.
    seed_test_data: bool = False

    # ---- Rate limiting ----
    # Guards login (brute force), password recovery (account enumeration and
    # inbox bombing) and the endpoints that cost money per call. Counters are
    # per-process; see app/ratelimit.py for why that is correct here and what
    # would have to change if the app is ever run with several workers.
    rate_limit_enabled: bool = True
    # How many proxies sit in front of the app. 0 = none (on-premise LAN), so
    # the peer address is the client. 1 = one reverse proxy or platform router
    # (Render, nginx), so the real client is the last X-Forwarded-For entry.
    # Getting this wrong in either direction breaks rate limiting: too low and
    # every user shares the proxy's bucket, too high and a caller can forge
    # the header to escape the limit entirely.
    trusted_proxy_count: int = 0

    # ---- Outbound email (verification + password-reset codes) ----
    # Transport. "smtp" suits an on-premise server and local Docker. Managed
    # hosts (Render, Heroku, Fly) null-route outbound ports 25/465/587 to stop
    # spam, so SMTP there fails with "[Errno 101] Network is unreachable" no
    # matter how correct the credentials are — use an HTTPS provider instead:
    #   resend | brevo | sendgrid   (port 443, never blocked)
    # Those need EMAIL_API_KEY and a SMTP_FROM the provider has verified.
    email_provider: str = "smtp"
    email_api_key: str = ""
    # Any SMTP server. For Gmail, SMTP_PASSWORD must be an *app password*
    # (16 characters, generated in the Google account security settings) — a
    # normal account password is refused. Leave SMTP_HOST empty to disable
    # email entirely: the affected features then report that they are
    # unavailable instead of failing at send time.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # defaults to smtp_user when empty
    # False = STARTTLS on port 587 (Gmail's default). True = implicit TLS on 465.
    smtp_ssl: bool = False
    # How long an emailed code stays valid, and how many wrong guesses are
    # tolerated before it is burned.
    code_expire_minutes: int = 15
    code_max_attempts: int = 5

    # ---- Predictive Maintenance Module ----
    # Where serialized Level 2 models are stored (mounted volume in Docker).
    models_dir: str = "/models"
    # Hour (0-23, in local_timezone) at which the nightly risk-scoring job runs.
    prediction_run_hour: int = 2
    # Set false to disable the scheduled nightly job (e.g. in tests / dev).
    prediction_scheduler_enabled: bool = True

    # ---- AI assistant & weekly report ----
    # Provider-neutral: any OpenAI-COMPATIBLE chat-completions endpoint works,
    # so switching vendor is a .env change, never a code change:
    #   OpenAI  → https://api.openai.com/v1        model: gpt-4o-mini
    #   Groq    → https://api.groq.com/openai/v1   model: openai/gpt-oss-120b
    #   Ollama  → http://host.docker.internal:11434/v1 (local; model must
    #             support tools — e.g. qwen2.5:3b. phi3 does NOT.)
    # The key lives ONLY in .env. Empty key = AI disabled gracefully: the
    # assistant says "not configured" and weekly reports still generate with
    # all their tool data and charts, just without narrative.
    # NOTE: with a cloud provider, intervention text leaves the plant — confirm
    # with IT that this is acceptable for production data (see CDC §9.2).
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    # Weekly AI report generation (Monday, 30 min after the nightly-scoring hour).
    ai_report_enabled: bool = True

    model_config = {"env_file": ".env", "extra": "ignore"}

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """Force the psycopg2 dialect on a bare PostgreSQL URL.

        Only the scheme is touched: credentials, host, database and query
        parameters are left exactly as given.
        """
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg2://" + value[len(prefix):]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()

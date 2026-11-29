from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
import os
from pathlib import Path

# Determine project root (parent of backend/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

#: The shipped placeholder for SECRET_KEY. Anyone with the repository knows it,
#: so a deployment still using it is one where session tokens can be forged.
PLACEHOLDER_SECRET_KEY = "your-secret-key-here"


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://postgres:your-password@db.your-project.supabase.co:5432/postgres?sslmode=require"
    REDIS_URL: str = "redis://localhost:6379"
    AZURE_OPENAI_API_KEY: str = "mock-key"
    # Serve every model call from the deterministic in-process stub instead of
    # calling Azure. Intended for browser end-to-end runs: pointing them at an
    # unreachable endpoint means each turn pays the full retry timeout before
    # falling back, which makes the suite slow and timing-sensitive for reasons
    # that have nothing to do with the product. Default off; opt in explicitly.
    AI_USE_MOCK: bool = False
    AZURE_OPENAI_ENDPOINT: str = "https://mock.openai.azure.com"
    AZURE_OPENAI_DEPLOYMENT: str = "gpt-4"
    # Optional faster/cheaper deployment (e.g. gpt-4o-mini) used for streaming
    # general-chat replies to lower time-to-first-token. Falls back to
    # AZURE_OPENAI_DEPLOYMENT when empty.
    AZURE_OPENAI_FAST_DEPLOYMENT: str = ""
    AZURE_OPENAI_API_VERSION: str = "2024-12-01-preview"
    # ---- AI provider plumbing (see ai_client/__init__.py) -----------------
    # "auto" picks plain OpenAI when OPENAI_API_KEY is set and Azure is not
    # configured, else Azure. Force with "azure" | "openai" | "mock".
    AI_PROVIDER: str = "auto"
    # Plain OpenAI (or any OpenAI-compatible server via OPENAI_BASE_URL).
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_FAST_MODEL: str = ""
    OPENAI_BASE_URL: str = ""
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT: str = ""
    AZURE_OPENAI_RETRY_ATTEMPTS: int = 1
    # Hard per-request timeout for every model call (seconds).
    AI_REQUEST_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_RETRIES: int = 1
    # Max time a streamed chat reply may take before falling back (ms).
    CHAT_STREAM_TIMEOUT_MS: int = 12000
    # Where attachments are stored (empty = backend/uploads, outside the source tree).
    UPLOAD_DIR: str = ""
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024
    # Mask Aadhaar / PAN / card / IFSC numbers before text is sent to the model.
    AI_REDACT_PII: bool = True
    # Neutralise obvious prompt-injection attempts before text reaches the model.
    AI_INJECTION_GUARD: bool = True
    # Crisis / self-harm gate: notify HR's wellbeing contact (no message text).
    CRISIS_NOTIFY_HR: bool = True
    # Optional override of the emergency-number sentence in the crisis reply.
    CRISIS_EMERGENCY_TEXT: str = ""
    # RAG: minimum blended (0.7*cosine + 0.3*keyword) score for a chunk to count as a hit.
    RAG_MIN_SCORE: float = 0.4
    # Extra model call that rewrites long free-chat replies shorter. Off: it can
    # replace a good answer with a worse one and costs a second round trip.
    CHAT_COMPRESS_REPLIES: bool = False
    # Optional JSON object {"question phrase": "answer"} of REAL company facts the
    # bot may state directly (e.g. {"who is the ceo": "..."}). Empty = every company
    # fact must come from the policy knowledge base or the bot says it is unavailable.
    COMPANY_FAQ_JSON: str = ""
    # Signs every session JWT. The value below is a placeholder that is public
    # in this repository — it is not a usable default. validate_security_settings()
    # refuses to start the app while it is still in place; see that function.
    SECRET_KEY: str = PLACEHOLDER_SECRET_KEY
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    VITE_API_URL: str = "http://localhost:8000"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    ENABLE_WHATSAPP_CHANNEL: bool = False
    # On by default — the agent only intercepts explicit weather / restaurant /
    # cafeteria keywords and falls back cleanly when no provider key is set
    # (weather works out of the box via open-meteo, no key required).
    ENABLE_LIFE_ASSISTANT: bool = True
    ENABLE_PRODUCTIVITY_AGENT: bool = False
    ENABLE_MULTI_AGENT_ORCHESTRATION: bool = False
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_DEFAULT_USER_EMAIL: str = "emp1@mark.ai"
    WHATSAPP_USER_MAP: str = ""
    ENABLE_WHATSAPP_OUTBOUND: bool = False
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_FROM: str = ""
    # When true, validates X-Twilio-Signature on inbound /whatsapp/webhook hits.
    # Set false for local ngrok testing where URL rewriting breaks the HMAC.
    WHATSAPP_VALIDATE_SIGNATURE: bool = True

    # Microsoft Teams — Incoming Webhook for HR fan-out (alerts, patterns, etc.).
    # Create a webhook on the target channel ("Connectors" → "Incoming Webhook"),
    # paste the URL here, flip the flag, and posts go to that channel. Empty =
    # no-op (every Teams call returns False cleanly, the alert path is untouched).
    ENABLE_TEAMS_NOTIFICATIONS: bool = False
    TEAMS_WEBHOOK_URL: str = ""
    # Used in the "Open in MARK" deep link on the cards; falls back to no link
    # when empty.
    TEAMS_DASHBOARD_URL: str = ""

    LIFE_WEATHER_BASE_URL: str = "https://api.open-meteo.com/v1/forecast"
    LIFE_GEOCODE_BASE_URL: str = "https://geocoding-api.open-meteo.com/v1/search"
    # City used for "weather" questions that name no city. Empty = the bot asks.
    LIFE_DEFAULT_CITY: str = ""
    LIFE_PLACES_API_URL: str = ""
    LIFE_PLACES_API_KEY: str = ""
    LIFE_CAFETERIA_MENU_JSON: str = ""
    # When true, skips heavy paths (lexicon-only sentiment in chat, fewer DB writes in tests).
    FAST_CHAT_MODE: bool = False
    # Chat API: use lexicon-only for synchronous sentiment (avoids hybrid LLM latency per turn).
    CHAT_SYNC_LEXICON_SENTIMENT: bool = True
    # Skip orchestrator intelligence LLM snapshot (saves one model call per message when MARK pipeline is on).
    CHAT_SKIP_INTELLIGENCE_SNAPSHOT: bool = True
    # Run wellbeing / memory side-effects after the HTTP response (faster TTFB on POST /chat/message).
    CHAT_DEFER_NONBLOCKING_SIDE_EFFECTS: bool = True
    SENTIMENT_STALE_DAYS: int = 7
    # Sustained negative sentiment: alert HR after N negative logs within a rolling window (not single-turn spikes).
    SUSTAINED_NEGATIVE_WINDOW_DAYS: int = 7
    SUSTAINED_NEGATIVE_MIN_MESSAGES: int = 3
    SUSTAINED_RISK_ALERT_COOLDOWN_HOURS: int = 24
    SUSTAINED_RISK_ALERTS_ENABLED: bool = True
    # Single-turn alerting (see sentiment_alerts.py). Scores are 0–100.
    # Alert when one message scores at or below this.
    SENTIMENT_ALERT_THRESHOLD: int = 30
    # Alert when conversation-level risk reaches or exceeds this.
    RISK_ALERT_THRESHOLD: int = 70
    # Minimum gap between alerts for the same employee, so HR isn't spammed.
    ALERT_COOLDOWN_MINUTES: int = 30
    # Comma-separated emotions that raise an alert on their own.
    EMOTION_ALERT_TRIGGERS: str = "burnout,exhaustion,betrayal,injustice,panic"
    # Hybrid sentiment: Azure chat JSON classifier first, lexicon fallback (see sentiment_llm.py).
    SENTIMENT_HYBRID_ENABLED: bool = True
    SENTIMENT_LLM_MAX_CHARS: int = 2000
    SENTIMENT_LLM_TIMEOUT_SECONDS: float = 12.0
    # When LLM and lexicon disagree (label or large score gap), blend scores with this LLM weight.
    SENTIMENT_BLEND_ON_DISAGREEMENT: bool = True
    SENTIMENT_BLEND_SCORE_GAP_THRESHOLD: float = 0.45
    SENTIMENT_BLEND_LLM_WEIGHT: float = 0.55
    # Employee-level score: blend last N message scores (0–100) into rolling aggregate (0 disables).
    SENTIMENT_ROLLING_TURNS: int = 5
    SENTIMENT_ROLLING_BLEND_WEIGHT: float = 0.25
    # Enhanced sentiment: context-aware, sarcasm detection, improved emotion detection
    USE_ENHANCED_SENTIMENT: bool = True
    # MARK intelligence — orchestrator LLM/lexicon snapshot → sentiment_logs + employee_scores
    ENABLE_MARK_INTELLIGENCE_PIPELINE: bool = True
    INTELLIGENCE_USE_LLM: bool = True
    INTELLIGENCE_ASYNC_QUEUE_ENABLED: bool = False

    # Employee Assistance Program resources surfaced when the bot detects distress.
    # JSON list of {label, url, description}; empty string falls back to safe defaults.
    EAP_RESOURCES_JSON: str = ""

    # IANA timezone used to compute "today" and "end of day" for daily-ritual
    # greetings when a user has no per-user timezone. Falls back to UTC if invalid.
    DEFAULT_DISPLAY_TIMEZONE: str = "Asia/Kolkata"
    # Local hour (0–23) at/after which the first chat of the day uses the
    # end-of-day wind-down opener instead of the morning check-in.
    WIND_DOWN_HOUR: int = 17

    # When true, proactive nudges that pass the rule-based suppression gate are
    # additionally checked by an LLM ("would this nudge help right now?").
    # Default off so behaviour is rule-only and no per-nudge LLM cost is incurred
    # until explicitly enabled. Fails open (allows the nudge) on any LLM error.
    NUDGE_AI_GATING_ENABLED: bool = False

    # ---- Data retention -------------------------------------------------
    # All disabled by default (0 = keep forever), because deleting employee
    # records is a decision for the business and its lawyers, not a default
    # someone inherits from a config file. See docs/DATA_RETENTION.md.
    #
    # The useful shape is to expire the words while keeping the scores: HR
    # keeps the trends it acts on, and what an employee actually typed stops
    # existing. Nothing runs automatically — scripts/apply_retention.py does
    # the work, so deletion is always someone's explicit decision.
    RETENTION_CHAT_MESSAGES_DAYS: int = 0
    RETENTION_SENTIMENT_LOGS_DAYS: int = 0
    RETENTION_AUDIT_LOGS_DAYS: int = 0
    RETENTION_ANONYMOUS_FEEDBACK_DAYS: int = 0

    SUPABASE_URL: Optional[str] = None
    SUPABASE_SERVICE_KEY: Optional[str] = None
    SUPABASE_KEY: Optional[str] = None
    SUPABASE_JWT_SECRET: Optional[str] = None
    ALLOW_HEADER_ROLE_AUTH: bool = False

    # ---- Demo login -----------------------------------------------------
    # POST /api/v1/demo/login is unauthenticated and self-provisioning: it
    # takes any email, creates the account if missing, and hands back a signed
    # token. An address containing "hr" gets UserRole.hr, so on a reachable
    # deployment it is an open door to every HR surface — sentiment, tickets,
    # /metrics. Nothing in the product calls it; it exists for local demos.
    #
    # Off unless explicitly switched on, so forgetting to set it is the safe
    # outcome rather than the exposed one. The route is not mounted at all
    # when this is false — see main.py.
    ENABLE_DEMO_LOGIN: bool = False

    # ---- Deployment / environment -------------------------------------
    # "development" | "test" | "staging" | "production". Production-only checks in
    # validate_security_settings() key off this.
    ENVIRONMENT: str = "development"
    TESTING: bool = False
    DB_CREATE_ALL: bool = False
    ENABLE_ALERT_BACKGROUND: bool = True
    ENABLE_RAG: bool = True
    ENABLE_PROACTIVE: bool = True
    ENABLE_EVENT_BUS: bool = True
    ENABLE_ANALYTICS_EVENTS: bool = True
    ENABLE_TICKET_BULK_ACTIONS: bool = True
    ALERT_SCAN_INTERVAL_SECONDS: int = 86400
    # Comma-separated frontend origins allowed by CORS (empty = local dev defaults).
    CORS_ALLOW_ORIGINS: str = ""
    FRONTEND_BASE_URL: str = ""
    ANNUAL_LEAVE_DAYS: int = 25
    MONTHLY_AI_BUDGET: int = 1000
    CIRCUIT_BREAKER_FAILURES: int = 5
    CIRCUIT_BREAKER_TIMEOUT: int = 60
    CIRCUIT_BREAKER_SUCCESS: int = 2
    MARK_ENCRYPTION_KEY: str = ""
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    SENTRY_ENVIRONMENT: str = "development"
    SENTRY_RELEASE: str = ""
    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""
    CHAT_STREAM_TIMEOUT_MS: int = 12000

    # ---- Inbound email / outbound mail ---------------------------------
    # Shared secret for POST /email/inbound (X-Email-Hook-Secret). Required: the
    # endpoint answers 503 while it is unset instead of failing open.
    EMAIL_HOOK_SECRET: str = ""
    # Public self-registration is off by default (invite via POST /users).
    ALLOW_SELF_REGISTRATION: bool = False
    # Comma-separated allowed email domains for self-registration (empty = any).
    SELF_REGISTRATION_ALLOWED_DOMAINS: str = ""
    PASSWORD_MIN_LENGTH: int = 10
    LOGIN_MAX_FAILURES: int = 8
    LOGIN_LOCKOUT_MINUTES: int = 15

    # ---- Rate limiting / proxies ---------------------------------------
    # Comma-separated proxy IPs/CIDRs whose X-Forwarded-For is trusted ("*" = any).
    TRUSTED_PROXY_IPS: str = ""
    RATE_LIMIT_API_PER_HOUR: int = 2000
    RATE_LIMIT_CHAT_PER_HOUR: int = 200
    RATE_LIMIT_AI_PER_HOUR: int = 100
    RATE_LIMIT_AUTH_PER_HOUR: int = 60

    # ---- Webhooks --------------------------------------------------------
    # Allow webhook targets on private/loopback networks (local dev only).
    WEBHOOK_ALLOW_PRIVATE_URLS: bool = False

    # ---- SSO (OIDC) -------------------------------------------------------
    OIDC_CLIENT_ID: str = ""
    OIDC_CLIENT_SECRET: str = ""
    OIDC_ISSUER: str = ""
    OIDC_PROVIDER_NAME: str = "SSO"
    OIDC_SCOPES: str = "openid email profile"
    OIDC_PROVIDER_KEY: str = "oidc"
    OIDC_REDIRECT_URI: str = ""
    OIDC_AUTO_PROVISION: bool = True

    # ---- Billing ----------------------------------------------------------
    STRIPE_API_KEY: str = ""
    STRIPE_SUBSCRIPTION_ID: str = ""
    STRIPE_CUSTOMER_ID: str = ""
    BILLING_SEAT_LIMIT: int = 0
    BILLING_RENEWAL_DAYS: int = 30
    BILLING_PLAN_NAME: str = ""
    BILLING_PLAN_TIER: str = ""
    BILLING_CYCLE: str = ""
    BILLING_CURRENCY: str = "USD"
    BILLING_MONTHLY_ESTIMATE: float = 0.0

    # ---- HRMS / payroll providers ----------------------------------------
    WORKDAY_BASE_URL: str = ""
    WORKDAY_API_TOKEN: str = ""
    SAP_SUCCESSFACTORS_BASE_URL: str = ""
    SAP_SUCCESSFACTORS_API_TOKEN: str = ""
    ADP_BASE_URL: str = ""
    ADP_API_TOKEN: str = ""
    RAZORPAY_BASE_URL: str = ""
    RAZORPAY_API_TOKEN: str = ""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()


def live_setting(name: str):
    """Read a setting, letting a live process env var override the loaded value.

    ``Settings`` already merges ``.env`` with the process environment at import
    time; consulting ``os.environ`` first additionally honours values changed at
    runtime (tests, operators using a process manager) while still falling back
    to ``.env``-provided values -- unlike a bare ``os.getenv``.
    """
    default = getattr(settings, name)
    raw = os.environ.get(name)
    if raw is None:
        return default
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        try:
            return int(raw)
        except ValueError:
            return default
    if isinstance(default, float):
        try:
            return float(raw)
        except ValueError:
            return default
    return raw


class InsecureConfiguration(RuntimeError):
    """Raised when a setting would make the running app trivially compromised."""


def validate_security_settings(config: Optional[Settings] = None) -> None:
    """Refuse to run with credentials that are public or absent.

    Called from the application lifespan, so a misconfigured deployment fails
    at startup with a readable message instead of serving traffic that anyone
    holding this repository can forge tokens for.

    There is deliberately no escape hatch — no TESTING or DEBUG bypass. A
    bypass is the thing that ends up set in production. Generating a key is
    one line:

        python -c "import secrets; print(secrets.token_urlsafe(48))"
    """
    config = config or settings
    secret = (config.SECRET_KEY or "").strip()

    if not secret:
        raise InsecureConfiguration(
            "SECRET_KEY is empty. Session tokens cannot be signed. Set it in "
            "the environment (or .env) before starting the app."
        )
    if secret == PLACEHOLDER_SECRET_KEY:
        raise InsecureConfiguration(
            "SECRET_KEY is still the placeholder shipped in this repository "
            f"({PLACEHOLDER_SECRET_KEY!r}). Every session token would be "
            "forgeable by anyone who has read the source. Generate one with: "
            'python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )

    if (config.ENVIRONMENT or "").strip().lower() == "production":
        problems = []
        if len(secret) < 32:
            problems.append("SECRET_KEY must be at least 32 characters")
        if config.ENABLE_DEMO_LOGIN:
            problems.append("ENABLE_DEMO_LOGIN must be false")
        if config.ALLOW_HEADER_ROLE_AUTH:
            problems.append("ALLOW_HEADER_ROLE_AUTH must be false")
        if config.AI_USE_MOCK:
            problems.append("AI_USE_MOCK must be false")
        if config.DB_CREATE_ALL:
            problems.append("DB_CREATE_ALL must be false (schema is owned by alembic)")
        if config.DATABASE_URL.startswith("sqlite"):
            problems.append("DATABASE_URL must not be SQLite")
        if not (config.CORS_ALLOW_ORIGINS or "").strip():
            problems.append("CORS_ALLOW_ORIGINS must list the production frontend origin(s)")
        if problems:
            raise InsecureConfiguration(
                "Refusing to start with ENVIRONMENT=production: " + "; ".join(problems)
            )


DEFAULT_CORS_ORIGINS = [
    "http://localhost:8080", "http://localhost:5173", "http://localhost:3000",
    "http://127.0.0.1:8080", "http://127.0.0.1:5173", "http://127.0.0.1:3000",
]


def allowed_frontend_origins() -> list:
    """Origins this deployment trusts for browser redirects and CORS."""
    raw = str(live_setting("CORS_ALLOW_ORIGINS") or "").strip()
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()] if raw else list(DEFAULT_CORS_ORIGINS)
    for extra in (live_setting("FRONTEND_BASE_URL"), live_setting("VITE_API_URL")):
        extra = str(extra or "").strip().rstrip("/")
        if extra and extra not in origins:
            origins.append(extra)
    return origins

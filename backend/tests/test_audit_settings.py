"""Audit P0-11 / P1-29 / P1-30: settings come from Settings (.env aware), not bare os.getenv."""
import pytest

from app.config import InsecureConfiguration, Settings, live_setting, settings, validate_security_settings


def test_values_only_in_dotenv_are_visible(tmp_path):
    envfile = tmp_path / ".env"
    envfile.write_text("EMAIL_HOOK_SECRET=abc123\nSMTP_HOST=smtp.example.com\nOIDC_ISSUER=https://idp.example.com\n")
    s = Settings(_env_file=envfile)
    assert s.EMAIL_HOOK_SECRET == "abc123"
    assert s.SMTP_HOST == "smtp.example.com"
    assert s.OIDC_ISSUER == "https://idp.example.com"


def test_live_setting_prefers_process_env_then_settings(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setattr(settings, "SMTP_HOST", "from-dotenv")
    assert live_setting("SMTP_HOST") == "from-dotenv"
    monkeypatch.setenv("SMTP_HOST", "from-env")
    assert live_setting("SMTP_HOST") == "from-env"
    monkeypatch.setenv("SMTP_PORT", "2525")
    assert live_setting("SMTP_PORT") == 2525
    monkeypatch.setenv("SMTP_USE_TLS", "false")
    assert live_setting("SMTP_USE_TLS") is False


def test_smtp_config_reads_settings(monkeypatch):
    from app.services.email_sender import _smtp_config
    for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL", "SMTP_USE_TLS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.dotenv.test")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "hr@dotenv.test")
    host, port, _u, _p, from_email, _tls = _smtp_config()
    assert (host, from_email, port) == ("smtp.dotenv.test", "hr@dotenv.test", 587)


def test_sso_state_is_signed_with_real_secret(monkeypatch):
    from app.api.v1 import sso
    monkeypatch.delenv("SECRET_KEY", raising=False)
    assert sso._secret() == settings.SECRET_KEY
    assert sso._secret() != "your-secret-key-here"


def test_cors_origins_come_from_settings(monkeypatch):
    from app.config import allowed_frontend_origins
    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)
    monkeypatch.setattr(settings, "CORS_ALLOW_ORIGINS", "https://hr.example.com, https://b.example.com")
    assert allowed_frontend_origins()[:2] == ["https://hr.example.com", "https://b.example.com"]


def _prod(**kw):
    base = dict(SECRET_KEY="k" * 40, ENVIRONMENT="production", DATABASE_URL="postgresql://u:p@h/db",
                CORS_ALLOW_ORIGINS="https://hr.example.com", ENABLE_DEMO_LOGIN=False, AI_USE_MOCK=False)
    base.update(kw)
    return Settings(_env_file=None, **base)


def test_production_guards():
    validate_security_settings(_prod())
    for bad in (
        dict(SECRET_KEY="short"), dict(ENABLE_DEMO_LOGIN=True), dict(AI_USE_MOCK=True),
        dict(ALLOW_HEADER_ROLE_AUTH=True), dict(DB_CREATE_ALL=True),
        dict(DATABASE_URL="sqlite:///./x.db"), dict(CORS_ALLOW_ORIGINS=""),
    ):
        with pytest.raises(InsecureConfiguration):
            validate_security_settings(_prod(**bad))


def test_development_is_not_restricted():
    validate_security_settings(Settings(_env_file=None, SECRET_KEY="dev-secret", ENVIRONMENT="development"))

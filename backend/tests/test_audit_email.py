"""Audit P0-5: inbound email fails closed; /email/send is not an open relay."""
BODY = {"provider": "x", "from_email": "ceo@evil.com", "to_email": "test@example.com",
        "subject": "URGENT", "body": "wire money"}


def test_inbound_503_when_secret_unset(client, test_user, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "EMAIL_HOOK_SECRET", "")
    monkeypatch.delenv("EMAIL_HOOK_SECRET", raising=False)
    assert client.post("/api/v1/email/inbound", json=BODY).status_code == 503


def test_inbound_requires_correct_secret(client, test_user, monkeypatch):
    monkeypatch.setenv("EMAIL_HOOK_SECRET", "s3cret-value")
    assert client.post("/api/v1/email/inbound", json=BODY).status_code == 401
    assert client.post("/api/v1/email/inbound", json=BODY, headers={"x-email-hook-secret": "nope"}).status_code == 401
    r = client.post("/api/v1/email/inbound", json=BODY, headers={"x-email-hook-secret": "s3cret-value"})
    assert r.status_code == 202


def test_inbound_secret_from_settings_object(client, test_user, monkeypatch):
    """A value that only came from .env (Settings) must be honoured."""
    from app.config import settings
    monkeypatch.delenv("EMAIL_HOOK_SECRET", raising=False)
    monkeypatch.setattr(settings, "EMAIL_HOOK_SECRET", "from-dotenv")
    r = client.post("/api/v1/email/inbound", json=BODY, headers={"x-email-hook-secret": "from-dotenv"})
    assert r.status_code == 202


def test_employee_cannot_send_to_others(client, auth_headers, test_user):
    r = client.post("/api/v1/email/send", headers=auth_headers,
                    json={"to": "victim@corp.com", "subject": "s", "body": "b"})
    assert r.status_code == 403
    r = client.post("/api/v1/email/send", headers=auth_headers,
                    json={"to": test_user.email, "subject": "s", "body": "b", "cc": ["x@y.com"]})
    assert r.status_code == 403

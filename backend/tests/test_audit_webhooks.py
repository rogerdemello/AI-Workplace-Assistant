"""Audit P0-4: webhook ownership, SSRF validation, delivery history, fan-out scope."""
import httpx
import pytest

from app.auth import create_access_token, hash_password
from app.models.user import User, UserRole, UserStatus


def _body(**kw):
    b = {"name": "w1", "url": "https://hooks.example.com/x", "event_type": "email_received"}
    b.update(kw)
    return b


def test_employee_cannot_create_or_list(client, auth_headers):
    assert client.post("/api/v1/webhooks", json=_body(), headers=auth_headers).status_code == 403
    assert client.get("/api/v1/webhooks", headers=auth_headers).status_code == 403


@pytest.mark.parametrize("bad", [
    {"url": "http://169.254.169.254/latest/meta-data/"},
    {"url": "https://169.254.169.254/latest/meta-data/"},
    {"url": "https://127.0.0.1:8000/admin"},
    {"url": "https://localhost/x"},
    {"url": "https://10.0.0.5/x"},
    {"url": "file:///etc/passwd"},
    {"method": "DELETE"},
    {"max_retries": -5},
    {"max_retries": 500},
])
def test_ssrf_and_bad_params_rejected(client, hr_auth_headers, bad):
    r = client.post("/api/v1/webhooks", json=_body(**bad), headers=hr_auth_headers)
    assert r.status_code == 422, r.text


def test_secret_returned_once_and_ownership_enforced(client, db, hr_auth_headers):
    r = client.post("/api/v1/webhooks", json=_body(), headers=hr_auth_headers)
    assert r.status_code == 201
    assert r.json()["secret"]
    wid = r.json()["id"]
    assert client.get(f"/api/v1/webhooks/{wid}", headers=hr_auth_headers).json()["secret"] is None
    other = User(email="hr2@example.com", name="HR2", hashed_password=hash_password("x" * 10),
                 role=UserRole.hr, status=UserStatus.active)
    db.add(other); db.commit(); db.refresh(other)
    h2 = {"Authorization": "Bearer " + create_access_token({"sub": str(other.id), "role": "hr"})}
    assert client.get(f"/api/v1/webhooks/{wid}", headers=h2).status_code == 404
    assert client.delete(f"/api/v1/webhooks/{wid}", headers=h2).status_code == 404
    assert client.get(f"/api/v1/webhooks/{wid}/deliveries", headers=h2).status_code == 404


def test_delivery_is_recorded_and_signed(client, db, hr_auth_headers, monkeypatch):
    sent = {}

    def fake_request(method, url, content=None, headers=None, **kw):
        sent["headers"] = headers
        return httpx.Response(200, text="ok", request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", fake_request)
    wid = client.post("/api/v1/webhooks", json=_body(), headers=hr_auth_headers).json()["id"]
    from app.services import webhook_service
    webhook_service.trigger_webhooks(db, "email_received", {"ticket_id": "t"})
    hist = client.get(f"/api/v1/webhooks/{wid}/deliveries", headers=hr_auth_headers).json()
    assert len(hist) == 1 and hist[0]["is_successful"] is True
    assert sent["headers"]["X-Webhook-Signature"].startswith("sha256=")
    assert client.get(f"/api/v1/webhooks/{wid}", headers=hr_auth_headers).json()["total_requests"] == 1


def test_fanout_skips_demoted_owner(client, db, hr_user, hr_auth_headers, monkeypatch):
    calls = []
    monkeypatch.setattr(httpx, "request", lambda *a, **k: calls.append(1) or httpx.Response(200, request=httpx.Request("POST", "https://x")))
    client.post("/api/v1/webhooks", json=_body(), headers=hr_auth_headers)
    hr_user.role = UserRole.employee
    db.commit()
    from app.services import webhook_service
    webhook_service.trigger_webhooks(db, "email_received", {})
    assert calls == []


def test_blocked_target_at_delivery_time(client, db, hr_auth_headers, monkeypatch):
    wid = client.post("/api/v1/webhooks", json=_body(), headers=hr_auth_headers).json()["id"]
    from app.models.webhook import Webhook
    import uuid
    row = db.query(Webhook).filter(Webhook.id == uuid.UUID(wid)).first()
    row.url = "https://169.254.169.254/latest"
    db.commit()
    called = []
    monkeypatch.setattr(httpx, "request", lambda *a, **k: called.append(1))
    from app.services import webhook_service
    recs = webhook_service.trigger_webhooks(db, "email_received", {})
    assert called == [] and recs and recs[0]["is_successful"] is False

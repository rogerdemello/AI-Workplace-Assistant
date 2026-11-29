"""Audit P1 items: 401 for missing credentials, WAF no longer rejects HR questions,
attachments hardening, anonymous feedback triage, leave rules, change-password, billing."""
import io
from datetime import date, timedelta

import pytest


def test_missing_credentials_is_401_with_www_authenticate(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.headers.get("www-authenticate", "").lower() == "bearer"


@pytest.mark.parametrize("q", [
    "how to select a benefits plan", "I want to create a ticket",
    "Can I update my address; it's urgent",
])
def test_waf_does_not_block_natural_questions(client, auth_headers, q):
    r = client.get("/api/v1/tickets", params={"status": "open", "note": q}, headers=auth_headers)
    assert r.status_code == 200


def test_waf_still_blocks_script_injection(client, auth_headers):
    r = client.get("/api/v1/tickets", params={"note": "<script>alert(1)</script>"}, headers=auth_headers)
    assert r.status_code == 400


def test_attachments_ownership_and_type(client, db, auth_headers, hr_auth_headers):
    from app.models.user import User, UserRole, UserStatus
    from app.models.ticket import Ticket, TicketPriority
    other = User(email="o@example.com", name="O", hashed_password="x", role=UserRole.employee, status=UserStatus.active)
    db.add(other)
    db.commit()
    db.refresh(other)
    t = Ticket(user_id=other.id, query="q", category="general", priority=TicketPriority.low)
    db.add(t)
    db.commit()
    db.refresh(t)
    params = {"entity_type": "ticket", "entity_id": str(t.id)}
    f = {"file": ("a.pdf", io.BytesIO(b"%PDF"), "application/pdf")}
    assert client.post("/api/v1/attachments", params=params, files=f, headers=auth_headers).status_code == 404
    bad = {"file": ("a.html", io.BytesIO(b"<html>"), "text/html")}
    assert client.post("/api/v1/attachments", params=params, files=bad, headers=hr_auth_headers).status_code == 415


def test_attachment_size_cap(client, db, test_user, auth_headers, monkeypatch, tmp_path):
    from app.api.v1 import attachments
    from app.config import settings
    from app.models.ticket import Ticket, TicketPriority
    monkeypatch.setattr(attachments, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 10)
    t = Ticket(user_id=test_user.id, query="q", category="general", priority=TicketPriority.low)
    db.add(t)
    db.commit()
    db.refresh(t)
    params = {"entity_type": "ticket", "entity_id": str(t.id)}
    big = {"file": ("a.pdf", io.BytesIO(b"x" * 50), "application/pdf")}
    assert client.post("/api/v1/attachments", params=params, files=big, headers=auth_headers).status_code == 413
    ok = {"file": ("a.pdf", io.BytesIO(b"x" * 5), "application/pdf")}
    assert client.post("/api/v1/attachments", params=params, files=ok, headers=auth_headers).status_code == 201


def test_anonymous_feedback_hr_triage(client, auth_headers, hr_auth_headers):
    r = client.post("/api/v1/feedback/anonymous", json={"category": "culture", "message": "hello"})
    assert r.status_code == 200
    assert client.get("/api/v1/feedback/anonymous", headers=auth_headers).status_code == 403
    rows = client.get("/api/v1/feedback/anonymous", headers=hr_auth_headers).json()
    assert len(rows) == 1 and "token" not in rows[0] and "user_id" not in rows[0]
    r = client.patch(f"/api/v1/feedback/anonymous/{rows[0]['id']}", json={"status": "resolved"}, headers=hr_auth_headers)
    assert r.status_code == 200 and r.json()["status"] == "resolved"


def _leave(client, hdr):
    start = date.today() + timedelta(days=10)
    return client.post("/api/v1/leave", headers=hdr, json={
        "leave_type": "paid", "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=1)).isoformat(), "reason": "trip"})


def test_hr_cannot_approve_own_leave(client, hr_auth_headers):
    r = _leave(client, hr_auth_headers)
    assert r.status_code in (200, 201), r.text
    lid = r.json()["id"]
    assert client.patch(f"/api/v1/leave/{lid}/approve", headers=hr_auth_headers).status_code == 403
    assert client.patch(f"/api/v1/leave/{lid}/reject", headers=hr_auth_headers).status_code == 403


def test_leave_balance_counts_only_paid(db, test_user):
    from app.api.v1.users_directory import _leave_balance_for_user
    from app.models.leave_request import LeaveRequest, LeaveStatus, LeaveType
    y = date.today().year
    for lt, d in ((LeaveType.paid, 2), (LeaveType.sick, 5), (LeaveType.work_from_home, 3)):
        db.add(LeaveRequest(user_id=test_user.id, leave_type=lt, start_date=date(y, 3, 1),
                            end_date=date(y, 3, d), status=LeaveStatus.approved, reason="r"))
    db.commit()
    annual, used, remaining = _leave_balance_for_user(db, test_user.id)
    assert used == 2 and remaining == annual - 2


def test_change_password_flow(client, test_user, auth_headers):
    bad = client.post("/api/v1/auth/change-password", headers=auth_headers,
                      json={"current_password": "wrong", "new_password": "a-brand-new-pass1"})
    assert bad.status_code == 400
    weak = client.post("/api/v1/auth/change-password", headers=auth_headers,
                       json={"current_password": "testpass123", "new_password": "short"})
    assert weak.status_code == 422
    ok = client.post("/api/v1/auth/change-password", headers=auth_headers,
                     json={"current_password": "testpass123", "new_password": "a-brand-new-pass1"})
    assert ok.status_code == 204
    r = client.post("/api/v1/auth/login", json={"email": "test@example.com", "password": "a-brand-new-pass1"})
    assert r.status_code == 200


def test_billing_not_configured_is_honest(client, hr_auth_headers, monkeypatch):
    monkeypatch.delenv("STRIPE_API_KEY", raising=False)
    monkeypatch.delenv("BILLING_PLAN_NAME", raising=False)
    body = client.get("/api/v1/billing/subscription", headers=hr_auth_headers).json()
    assert body["source"] == "not_configured" and body["renews_on"] == "" and body["monthly_estimate"] == 0


def test_alert_ack_bad_uuid_is_422(client, hr_auth_headers):
    assert client.patch("/api/v1/alerts/not-a-uuid/ack", headers=hr_auth_headers).status_code == 422

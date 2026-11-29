"""Regression tests for audit P0-1 (anonymous tickets) and P0-15 (ticket state)."""
import uuid

from app.models.ticket import Ticket
from app.models.sentiment_log import SentimentLog
from app.services.ticket import TicketService


def _anon_ticket(db, owner):
    svc = TicketService(db)
    t, _ = svc.create_ticket_with_dedup(owner.id, "anon concern", "complaint",
                                        __import__("app.models.ticket", fromlist=["x"]).TicketPriority.high,
                                        is_anonymous=True)
    svc.add_message(t.id, owner.id, "more detail")
    return t


def test_anonymous_ticket_messages_hide_sender(client, db, test_user, hr_auth_headers):
    t = _anon_ticket(db, test_user)
    r = client.get(f"/api/v1/tickets/{t.id}/messages", headers=hr_auth_headers)
    assert r.status_code == 200
    assert r.json() and all(m["sender_id"] is None for m in r.json())
    assert str(test_user.id) not in r.text


def test_anonymous_ticket_sentiment_history_hides_user(client, db, test_user, hr_auth_headers):
    t = _anon_ticket(db, test_user)
    r = client.get(f"/api/v1/tickets/{t.id}/sentiment-history", headers=hr_auth_headers)
    assert r.status_code == 200
    assert r.json()["user_id"] is None and r.json()["points"] == []
    assert str(test_user.id) not in r.text


def test_anonymous_ticket_checkin_and_related_blocked(client, db, test_user, hr_auth_headers):
    t = _anon_ticket(db, test_user)
    r = client.post(f"/api/v1/tickets/{t.id}/schedule-checkin", json={}, headers=hr_auth_headers)
    assert r.status_code == 409
    r = client.get(f"/api/v1/tickets/{t.id}/related", headers=hr_auth_headers)
    assert r.json() == []


def test_employee_cannot_change_priority_or_resolve(client, test_user, auth_headers):
    r = client.post("/api/v1/tickets", json={"query": "printer broken", "category": "it"}, headers=auth_headers)
    assert r.status_code == 200
    tid = r.json()["id"]
    assert client.patch(f"/api/v1/tickets/{tid}", json={"priority": "low"}, headers=auth_headers).status_code == 403
    assert client.patch(f"/api/v1/tickets/{tid}", json={"status": "resolved"}, headers=auth_headers).status_code == 403
    assert client.patch(f"/api/v1/tickets/{tid}", json={"status": "closed"}, headers=auth_headers).status_code == 200


def test_refile_same_text_after_close_works(client, hr_auth_headers, auth_headers):
    body = {"query": "need new laptop charger", "category": "it"}
    tid = client.post("/api/v1/tickets", json=body, headers=auth_headers).json()["id"]
    assert client.patch(f"/api/v1/tickets/{tid}", json={"status": "closed"}, headers=auth_headers).status_code == 200
    r = client.post("/api/v1/tickets", json=body, headers=auth_headers)
    assert r.status_code == 200 and r.json()["id"] != tid


def test_assign_requires_real_hr_assignee(client, hr_auth_headers, auth_headers, test_user, hr_user):
    tid = client.post("/api/v1/tickets", json={"query": "q1", "category": "it"}, headers=auth_headers).json()["id"]
    r = client.post(f"/api/v1/tickets/{tid}/assign", json={"assignee_id": str(uuid.uuid4())}, headers=hr_auth_headers)
    assert r.status_code == 422
    r = client.post(f"/api/v1/tickets/{tid}/assign", json={"assignee_id": str(test_user.id)}, headers=hr_auth_headers)
    assert r.status_code == 422
    r = client.post(f"/api/v1/tickets/{tid}/assign", json={"assignee_id": str(hr_user.id)}, headers=hr_auth_headers)
    assert r.status_code == 200

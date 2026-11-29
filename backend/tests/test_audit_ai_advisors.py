"""Regression tests: advisor registry/router and the `advisor` / `persona` response fields."""

import pytest

from app.models.ticket import Ticket
from app.services.advisors import ADVISORS, advisor_catalog, route_advisor


def test_registry_has_all_domains_with_personas():
    assert set(ADVISORS) == {"policy", "leave", "attendance", "payroll", "career", "wellbeing", "it_helpdesk", "general"}
    assert {a.persona for a in ADVISORS.values()} <= {"assistant", "advisor", "friend"}
    assert {c["key"] for c in advisor_catalog()} == set(ADVISORS)


@pytest.mark.parametrize("msg,intent,expected,persona", [
    ("I want to apply for leave", "leave_request", "leave", "assistant"),
    ("what's my leave balance", "leave_balance", "leave", "assistant"),
    ("What is our remote work policy?", "policy_query", "policy", "advisor"),
    ("health insurance for my parents", "benefits_question", "policy", "advisor"),
    ("Show my attendance for last month", "general_query", "attendance", "assistant"),
    ("What are the holidays this year?", "general_query", "attendance", "assistant"),
    ("How much is my CTC and when is my increment?", "general_query", "payroll", "advisor"),
    ("I need my payslip", "document_request", "payroll", "advisor"),
    ("How do I become a tech lead? Suggest courses", "general_query", "career", "advisor"),
    ("My laptop won't connect to VPN", "general_query", "it_helpdesk", "assistant"),
    ("I'm feeling really burned out", "general_query", "wellbeing", "friend"),
    ("I want to hurt myself", "crisis_support", "wellbeing", "friend"),
    ("remind me to submit timesheet at 5pm", "reminder", "general", "friend"),
])
def test_router_picks_advisor_and_persona(msg, intent, expected, persona):
    d = route_advisor(msg, intent)
    assert d.advisor == expected and d.persona == persona
    assert 0 < d.confidence <= 1 and d.reason


def test_active_flow_pins_the_advisor():
    assert route_advisor("tomorrow", "leave_request", "leave_request").advisor == "leave"
    assert route_advisor("Rahul", "ticket_create", "ticket").advisor == "general"


def _post(client, headers, text, cid=None):
    body = {"message": text}
    if cid:
        body["conversation_id"] = cid
    r = client.post("/api/v1/chat/message", headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(params=["fast", "mock_nonfast"])
def mode(request, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "FAST_CHAT_MODE", request.param == "fast")
    monkeypatch.setattr(settings, "AI_USE_MOCK", request.param != "fast")


def test_response_payload_has_advisor_and_persona(client, auth_headers, mode):
    body = _post(client, auth_headers, "What is my leave balance?")
    assert body["advisor"]["key"] == "leave"
    assert body["advisor"]["label"] == "Leave assistant"
    assert body["persona"] == "assistant"

    body = _post(client, auth_headers, "What is our remote work policy?")
    assert body["advisor"]["key"] == "policy" and body["persona"] == "advisor"

    body = _post(client, auth_headers, "I want to hurt myself")
    assert body["advisor"]["key"] == "wellbeing" and body["persona"] == "friend"


def test_attendance_is_honest_when_no_records_exist(client, auth_headers, mode):
    body = _post(client, auth_headers, "Can you show my attendance for last month?")
    assert body["advisor"]["key"] == "attendance"
    low = body["response"].lower()
    assert "not connected" in low or "can't show" in low
    assert "present" not in low or "can't" in low
    assert "mock response" not in low


def test_attendance_reports_real_leave_records(client, db, test_user, auth_headers, mode):
    from datetime import date, timedelta
    from app.models.leave_request import LeaveRequest, LeaveStatus, LeaveType

    today = date.today()
    db.add(LeaveRequest(user_id=test_user.id, start_date=today, end_date=today, leave_type=LeaveType.paid,
                        reason="x", status=LeaveStatus.approved))
    db.commit()
    body = _post(client, auth_headers, "show my attendance this month")
    assert "1 approved leave day" in body["response"]


def test_holidays_unavailable_not_invented(client, auth_headers, mode):
    body = _post(client, auth_headers, "What are the holidays this year?")
    low = body["response"].lower()
    assert "holiday calendar" in low and "don't have" in low
    assert "diwali" not in low and "christmas" not in low


def test_payroll_never_invents_salary(client, auth_headers, mode):
    body = _post(client, auth_headers, "How much is my CTC and when will my increment happen?")
    assert body["advisor"]["key"] == "payroll"
    low = body["response"].lower()
    assert "won't guess" in low or "aren't available" in low
    assert "mock response" not in low


def test_it_helpdesk_offers_ticket_and_creates_it_on_yes(client, db, test_user, auth_headers, mode):
    body = _post(client, auth_headers, "My laptop won't connect to VPN, can you help?")
    assert body["advisor"]["key"] == "it_helpdesk"
    assert "it ticket" in body["response"].lower()
    assert "paid time off" not in body["response"].lower()
    body2 = _post(client, auth_headers, "yes", body["conversation_id"])
    assert "raised an it ticket" in body2["response"].lower()
    tickets = db.query(Ticket).filter(Ticket.user_id == test_user.id).all()
    assert len(tickets) == 1 and tickets[0].category == "it"


def test_stream_done_event_carries_advisor(client, auth_headers, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "AI_USE_MOCK", True)
    monkeypatch.setattr(settings, "FAST_CHAT_MODE", False)
    cid = client.post("/api/v1/chat/conversations", headers=auth_headers).json()["id"]
    r = client.post(f"/api/v1/chat/conversations/{cid}/respond/stream", headers=auth_headers,
                    json={"message": "Show my attendance for last month"})
    assert r.status_code == 200
    assert '"advisor"' in r.text and "attendance" in r.text
    # stream path no longer bypasses the orchestrator for data questions
    assert "not connected" in r.text.lower() or "can't show" in r.text.lower()


def test_stream_policy_answer_keeps_sources_footer(client, db, test_user, auth_headers, monkeypatch):
    from app.config import settings
    from app.models.document import Document, DocumentChunk

    monkeypatch.setattr(settings, "AI_USE_MOCK", True)
    monkeypatch.setattr(settings, "FAST_CHAT_MODE", False)
    doc = Document(title="Parking Policy", file_path="/tmp/p.docx", uploaded_by=test_user.id, is_active=True)
    db.add(doc)
    db.flush()
    db.add(DocumentChunk(document_id=doc.id, chunk_index=0, embedding_id="e",
                         content="Parking: employees park in lot B with a valid permit sticker. Visitors use lot A."))
    db.commit()
    cid = client.post("/api/v1/chat/conversations", headers=auth_headers).json()["id"]
    r = client.post(f"/api/v1/chat/conversations/{cid}/respond/stream", headers=auth_headers,
                    json={"message": "What is the parking policy for employees permit?"})
    assert r.status_code == 200
    assert "Sources:" in r.text and "Parking Policy (chunk 1)" in r.text

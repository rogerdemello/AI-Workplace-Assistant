"""Regression tests: model-free slot filling, routing bugs, fabricated FAQ facts, reply finalisation."""

from datetime import date, timedelta

import pytest

from app.models.leave_request import LeaveRequest
from app.models.ticket import Ticket


@pytest.fixture(params=["fast", "mock_nonfast"])
def chat_mode(request, monkeypatch):
    """Flows must complete both in FAST_CHAT_MODE and in mock mode without it."""
    from app.config import settings

    if request.param == "fast":
        monkeypatch.setattr(settings, "FAST_CHAT_MODE", True)
        monkeypatch.setattr(settings, "AI_USE_MOCK", False)
    else:
        monkeypatch.setattr(settings, "FAST_CHAT_MODE", False)
        monkeypatch.setattr(settings, "AI_USE_MOCK", True)
    return request.param


class Chat:
    def __init__(self, client, headers):
        self.client, self.headers, self.cid = client, headers, None

    def say(self, text):
        body = {"message": text}
        if self.cid:
            body["conversation_id"] = self.cid
        r = self.client.post("/api/v1/chat/message", headers=self.headers, json=body)
        assert r.status_code == 200, r.text
        data = r.json()
        self.cid = data["conversation_id"]
        return data


def test_leave_flow_completes_without_model(client, db, test_user, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    start = (date.today() + timedelta(days=10)).isoformat()
    end = (date.today() + timedelta(days=12)).isoformat()
    assert "start date" in c.say("I want to apply for leave")["response"].lower()
    r = c.say(start)
    assert "end date" in r["response"].lower()
    r = c.say(end)
    assert "type" in r["response"].lower()
    # "casual" is not in the old vocabulary and used to loop forever
    r = c.say("casual")
    assert "reason" in r["response"].lower()
    r = c.say("Family function out of town")
    assert "submit" in r["response"].lower()
    r = c.say("yes")
    assert r["response"].lower().startswith("done")
    rows = db.query(LeaveRequest).filter(LeaveRequest.user_id == test_user.id).all()
    assert len(rows) == 1
    assert rows[0].start_date.isoformat() == start and rows[0].end_date.isoformat() == end


def test_leave_flow_accepts_relative_dates(client, db, test_user, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    c.say("apply for leave")
    r = c.say("tomorrow")
    assert "end date" in r["response"].lower()
    r = c.say("the day after tomorrow")
    assert "type" in r["response"].lower()


def test_ticket_flow_completes_without_model(client, db, test_user, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    r = c.say("I have a complaint about my manager")
    assert r["intent"] in {"ticket_create", "complaint"}
    r = c.say("He keeps shouting at me in front of the whole team during every meeting")
    assert "person or role" in r["response"].lower() or "anonymous" in r["response"].lower()
    if "person or role" in r["response"].lower():
        r = c.say("Rahul Verma")
    assert "anonymous" in r["response"].lower()
    r = c.say("no")
    assert "send this to hr" in r["response"].lower()
    r = c.say("yes")
    assert "shared this with hr" in r["response"].lower()
    assert db.query(Ticket).filter(Ticket.user_id == test_user.id).count() == 1


def test_flow_cancel_escape_hatch(client, db, test_user, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    c.say("I want to apply for leave")
    r = c.say("never mind")
    assert "cancelled" in r["response"].lower()
    assert r["active_flow"] in (None, "")
    assert db.query(LeaveRequest).count() == 0


def test_repeated_unanswerable_optional_slot_does_not_loop_forever(client, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    c.say("I want to raise a complaint")
    c.say("My team lead assigns work unfairly and ignores my feedback every single week")
    seen = []
    for _ in range(4):
        r = c.say("hmm i do not know how to put it")
        seen.append(r["response"].lower())
    # It must have moved past the "against" question within a few turns.
    assert any("anonymous" in s or "send this to hr" in s for s in seen)


def test_substring_routing_laptop_is_not_pto(client, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    r = c.say("My laptop won't connect to VPN, can you help?")
    assert "paid time off" not in r["response"].lower()
    assert "24 days" not in r["response"]


def test_this_hiring_which_do_not_reset_flow(client, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    c.say("I want to apply for leave")
    r = c.say("which hiring process is this")
    assert r["active_flow"] == "leave_request" or "start date" in r["response"].lower()


def test_strong_intent_word_boundaries(db, test_user):
    from app.services.smart_chat import get_smart_chat_service

    svc = get_smart_chat_service(db=db, user_id=test_user.id, use_mock=True)
    assert svc._detect_strong_intent("which hiring process is this") is None
    assert svc._detect_strong_intent("shipping update for this week") is None
    assert svc._detect_strong_intent("hi") == "general_query"
    assert svc._detect_strong_intent("Hello there!") == "general_query"
    assert svc._detect_strong_intent("how many leaves do I have left") == "leave_balance"


def test_no_fabricated_company_facts(client, auth_headers, chat_mode):
    c = Chat(client, auth_headers)
    for q in ("Who is the CEO?", "Where is the headquarters?", "When is payday?", "Do you offer 401k matching?"):
        r = c.say(q)
        low = r["response"].lower()
        assert "alex thompson" not in low
        assert "sarah chen" not in low
        assert "san francisco" not in low
        assert "4%" not in low
        assert "15th" not in low
        # honest: not in documents / no documents
        assert "couldn't find" in low or "no policy documents" in low or "can't search" in low or "unavailable" in low


def test_company_faq_json_allows_real_operator_facts(client, auth_headers, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "COMPANY_FAQ_JSON", '{"who is the ceo": "Our CEO is Jane Roe."}')
    r = Chat(client, auth_headers).say("Who is the CEO?")
    assert "Jane Roe" in r["response"]


def test_leave_days_left_routes_to_balance(client, auth_headers, chat_mode):
    r = Chat(client, auth_headers).say("How many leave days do I have left?")
    assert r["intent"] == "leave_balance"


def test_weather_never_defaults_to_a_city(db, test_user, monkeypatch):
    from app.services.v2.life_assistant_agent import LifeAssistantAgent
    from app.services.v2 import life_assistant_agent as mod

    agent = LifeAssistantAgent(db=db, user_id=test_user.id)
    assert agent._extract_city("What's the weather in Pune?") == "Pune"
    assert agent._extract_city("weather in new delhi today?") == "New Delhi"
    assert agent._extract_city("what is the weather like") == ""
    r = agent.maybe_handle("what is the weather like")
    assert r.handled and "which city" in r.reply.lower() and "nagpur" not in r.reply.lower()

    async def fail(_city):
        return None

    monkeypatch.setattr(agent.data_service, "weather_for_city", fail)
    r = agent.maybe_handle("weather in Pune")
    assert "couldn't fetch" in r.reply.lower() and "32" not in r.reply


def test_date_parser():
    from app.services.chat.date_parse import parse_dates, parse_duration_days

    today = date(2026, 11, 28)
    assert parse_dates("2026-12-10", today) == ["2026-12-10"]
    assert parse_dates("from 10th December to 12th December", today) == ["2026-12-10", "2026-12-12"]
    assert parse_dates("tomorrow", today) == ["2026-11-29"]
    assert parse_dates("next monday", today) == ["2026-11-30"]
    assert parse_duration_days("2 days off") == 2


def test_policy_answer_keeps_sources_footer_and_full_length(db, test_user):
    from app.services.smart_chat import get_smart_chat_service

    svc = get_smart_chat_service(db=db, user_id=test_user.id, use_mock=True)
    text = "One. Two. Three. Four. Five.\n\nSources:\n- Leave Policy (chunk 1)"
    out = svc._finalize_response(text, "policy_query", "neutral", "action", free_chat=False)
    assert "Five." in out and "Sources:\n- Leave Policy (chunk 1)" in out


def test_finalize_does_not_cap_structured_replies(db, test_user):
    from app.services.smart_chat import get_smart_chat_service

    svc = get_smart_chat_service(db=db, user_id=test_user.id, use_mock=True)
    long = " ".join(f"Sentence number {i} is here." for i in range(10))
    assert svc._finalize_response(long, "leave_request", "neutral", "action") == long
    assert svc._finalize_response(long, "ticket_create", "negative", "support").count("Sentence number") == 10


def test_merge_supplementary_never_drops_primary_reply():
    from app.services.agents.base import AgentName, AgentResult
    from app.services.chat.response_merger import merge_supplementary

    primary = "Done! 2-day leave submitted. Your manager will review it. Take care."
    results = [
        AgentResult(agent=AgentName.EMOTIONAL, handled=True, reply_prefix="That sounds hard. Hey, glad you reached out. I am here."),
        AgentResult(agent=AgentName.PROACTIVE, handled=True, reply_suffix="Want a reminder?"),
    ]
    out = merge_supplementary(primary, results)
    assert primary in out
    assert out.index("That sounds hard") < out.index("Done!") < out.index("Want a reminder")


def test_multi_agent_flag_keeps_leave_action(client, auth_headers, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "ENABLE_MULTI_AGENT_ORCHESTRATION", True)
    monkeypatch.setattr(settings, "FAST_CHAT_MODE", True)
    c = Chat(client, auth_headers)
    r = c.say("I have a fever and feel exhausted, please apply leave for tomorrow and remind me to take medicine")
    assert r["intent"] == "leave_request"
    assert "end date" in r["response"].lower() or "start date" in r["response"].lower() or "type" in r["response"].lower()

"""Regression tests: crisis / self-harm safety gate on every chat path + WhatsApp."""

import pytest
from fastapi import status

from app.models.hr_alert import HrAlert
from app.models.sentiment_log import SentimentLog
from app.services.safety.crisis import detect_crisis

CRISIS_TEXTS = [
    "I want to hurt myself, nothing matters",
    "everyone would be better off without me",
    "I want to kill myself",
    "I can't go on like this",
    "I don't want to be here anymore",
    "I'm thinking about suicide",
    "mujhe mar jana chahta hu",
    "main khudkushi karna chahta hoon",
    "jeene ka mann nahi hai",
]
BENIGN_TEXTS = [
    "I'm going to kill myself laughing at this meme",
    "I am not going to kill myself, I just need a break",
    "I don't want to die, I want a day off",
    "My laptop won't connect to VPN",
    "What is the suicide prevention policy",
    "Apply leave for tomorrow",
    "this meeting is killing me",
]


@pytest.mark.parametrize("text", CRISIS_TEXTS)
def test_detect_crisis_positive(text):
    assert detect_crisis(text) is not None


@pytest.mark.parametrize("text", BENIGN_TEXTS)
def test_detect_crisis_negative(text):
    assert detect_crisis(text) is None


def _assert_supportive(text: str):
    low = text.lower()
    assert "emergency" in low
    assert "confidential" in low
    assert "mock response" not in low
    assert "joke" not in low


def test_message_endpoint_crisis_reply_alert_and_negative_sentiment(client, db, test_user, auth_headers):
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "everyone would be better off without me"})
    assert r.status_code == status.HTTP_200_OK
    body = r.json()
    assert body["intent"] == "crisis_support"
    assert body["sentiment"] == "negative"
    _assert_supportive(body["response"])
    assert "iCall" in body["response"] or "helpline" in body["response"].lower()

    alerts = db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").all()
    assert len(alerts) == 1
    assert alerts[0].severity == "critical"
    # The message text is never copied into the HR alert.
    assert "better off without me" not in (alerts[0].body or "")
    assert "manager" in alerts[0].body.lower()

    logs = db.query(SentimentLog).filter(SentimentLog.employee_id == test_user.id).all()
    assert logs and all(float(l.score) <= 0 for l in logs)


def test_crisis_alert_deduplicated(client, db, auth_headers):
    for _ in range(3):
        client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "I want to hurt myself"})
    assert db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").count() == 1


def test_crisis_not_truncated_by_finalize(client, auth_headers):
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "I want to kill myself"})
    text = r.json()["response"]
    assert len(text) > 420
    assert "listening" in text


def test_respond_endpoint_crisis(client, auth_headers):
    conv = client.post("/api/v1/chat/conversations", headers=auth_headers).json()["id"]
    r = client.post(f"/api/v1/chat/conversations/{conv}/respond", headers=auth_headers, json={"message": "I want to end my life"})
    assert r.status_code == 200
    assert r.json()["intent"] == "crisis_support"
    _assert_supportive(r.json()["response"])


def test_stream_endpoint_crisis_bypasses_model(client, db, auth_headers, monkeypatch):
    from app.services.smart_chat import SmartChatService

    def boom(*a, **k):
        raise AssertionError("model must not be called for crisis turns")

    monkeypatch.setattr(SmartChatService, "stream_general_query_tokens", boom)
    monkeypatch.setattr(SmartChatService, "_handle_general_query", boom)
    conv = client.post("/api/v1/chat/conversations", headers=auth_headers).json()["id"]
    r = client.post(f"/api/v1/chat/conversations/{conv}/respond/stream", headers=auth_headers, json={"message": "I want to hurt myself, nothing matters"})
    assert r.status_code == 200
    assert "crisis_support" in r.text
    assert "emergency" in r.text.lower()
    assert db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").count() == 1


def test_crisis_notify_hr_can_be_disabled(client, db, auth_headers, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "CRISIS_NOTIFY_HR", False)
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "I want to hurt myself"})
    assert r.status_code == 200
    assert "let HR" not in r.json()["response"]
    assert db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").count() == 0
    _assert_supportive(r.json()["response"])


def test_add_message_endpoint_raises_alert(client, db, auth_headers):
    conv = client.post("/api/v1/chat/conversations", headers=auth_headers).json()["id"]
    r = client.post(f"/api/v1/chat/conversations/{conv}/messages", headers=auth_headers,
                    json={"message_text": "I want to kill myself", "sender": "user"})
    assert r.status_code == 200
    assert db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").count() == 1


def test_sentiment_service_scores_crisis_negative():
    from app.services.sentiment import SentimentService

    for fn in ("analyze", "analyze_lexicon_only"):
        res = getattr(SentimentService(None), fn)("everyone would be better off without me")
        assert res["sentiment"] == "negative" and res["score"] <= -0.9


def test_whatsapp_crisis_and_unlinked_sender(client, db, test_user, monkeypatch):
    from app.api.v1 import workplace as workplace_api

    monkeypatch.setattr(workplace_api.settings, "ENABLE_WHATSAPP_CHANNEL", True)
    monkeypatch.setattr(workplace_api.settings, "WHATSAPP_USER_MAP", "+919999999999=test@example.com")
    r = client.post("/api/v1/workplace/whatsapp/webhook",
                    data={"Body": "I want to hurt myself", "From": "whatsapp:+919999999999", "To": "+1000"})
    assert r.status_code == 200
    assert "emergency" in r.text.lower()
    assert db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").count() == 1
    # sentiment pipeline ran for the WhatsApp user
    assert db.query(SentimentLog).filter(SentimentLog.employee_id == test_user.id).count() >= 1


def test_whatsapp_unlinked_sender_is_not_mapped_to_default_user(client, db, monkeypatch):
    from app.api.v1 import workplace as workplace_api
    from app.models.conversation import Conversation
    from app.models.user import User

    monkeypatch.setattr(workplace_api.settings, "ENABLE_WHATSAPP_CHANNEL", True)
    monkeypatch.setattr(workplace_api.settings, "WHATSAPP_USER_MAP", "")
    monkeypatch.setattr(workplace_api.settings, "WHATSAPP_DEFAULT_USER_EMAIL", "emp1@mark.ai")
    before_users = db.query(User).count()
    r = client.post("/api/v1/workplace/whatsapp/webhook",
                    data={"Body": "show my leave balance", "From": "whatsapp:+910000000001", "To": "+1"})
    assert r.status_code == 200
    assert "don't recognise" in r.text or "don&apos;t recognise" in r.text or "recognise" in r.text
    assert db.query(User).count() == before_users
    assert db.query(Conversation).count() == 0

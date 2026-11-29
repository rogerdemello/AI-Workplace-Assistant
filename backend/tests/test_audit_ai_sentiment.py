"""Regression tests: crisis scoring, multilingual lexicon, reachable hybrid path, honest risk explanation."""

import pytest

from app.config import settings
from app.models.sentiment_log import SentimentLog
from app.services.sentiment import SentimentService


@pytest.mark.parametrize("text", [
    "Mujhe bahut tension ho rahi hai, manager bahut pareshan karta hai",
    "Je suis epuise et stresse",
    "Je suis épuisé et stressé",
    "my manager is harassing me and I feel unsafe",
    "I'm so burned out and can't take it anymore",
])
def test_distress_is_negative_in_both_analyzers(text):
    svc = SentimentService(None)
    assert svc.analyze(text)["sentiment"] == "negative"
    assert svc.analyze_lexicon_only(text)["sentiment"] == "negative"


@pytest.mark.parametrize("text", ["Merci beaucoup, super travail", "bahut accha laga, shukriya"])
def test_multilingual_positive(text):
    assert SentimentService(None).analyze_lexicon_only(text)["sentiment"] == "positive"


def test_hinglish_negation_accha_nahi_is_not_positive():
    assert SentimentService(None).analyze_lexicon_only("kaam accha nahi hai")["sentiment"] != "positive"


def test_better_off_without_me_is_never_positive():
    for fn in ("analyze", "analyze_lexicon_only"):
        r = getattr(SentimentService(None), fn)("everyone would be better off without me")
        assert r["sentiment"] == "negative" and r["score"] <= -0.9
        assert r.get("crisis") is True


def test_english_neutral_text_still_neutral():
    assert SentimentService(None).analyze_lexicon_only("What is the process for submitting a timesheet")["sentiment"] == "neutral"


def test_hybrid_llm_path_is_reachable_with_enhanced_analyzer(monkeypatch):
    """USE_ENHANCED_SENTIMENT used to return early, making the hybrid path dead code."""
    monkeypatch.setattr(settings, "USE_ENHANCED_SENTIMENT", True)
    monkeypatch.setattr(settings, "SENTIMENT_HYBRID_ENABLED", True)
    monkeypatch.setattr(settings, "SENTIMENT_BLEND_ON_DISAGREEMENT", True)
    monkeypatch.setattr(
        "app.services.sentiment.analyze_sentiment_with_llm",
        lambda text: {"sentiment": "negative", "score": -0.8, "source": "llm"},
    )
    r = SentimentService(None).analyze("The new onboarding flow is fine")
    assert r["source"] in {"hybrid", "llm"}
    assert r["score"] < 0


def test_llm_call_is_skipped_unless_live(monkeypatch):
    from app.services.sentiment_llm import analyze_sentiment_with_llm

    monkeypatch.setattr(settings, "SENTIMENT_HYBRID_ENABLED", True)
    monkeypatch.setattr(settings, "AI_USE_MOCK", True)
    assert analyze_sentiment_with_llm("I am unhappy") is None  # mock mode: no hybrid, no network


def test_deferred_pipeline_uses_hybrid_when_live(client, db, test_user, auth_headers, monkeypatch):
    import app.ai_client as ai_client

    monkeypatch.setattr(ai_client, "is_live", lambda: True)
    monkeypatch.setattr(settings, "SENTIMENT_HYBRID_ENABLED", True)
    monkeypatch.setattr(settings, "CHAT_DEFER_NONBLOCKING_SIDE_EFFECTS", True)
    monkeypatch.setattr(
        SentimentService,
        "analyze",
        lambda self, text, conversation_id=None: {"sentiment": "negative", "score": -0.6, "source": "hybrid", "text": text},
    )
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "The release process keeps blocking my team"})
    assert r.status_code == 200
    db.expire_all()
    rows = db.query(SentimentLog).filter(SentimentLog.employee_id == test_user.id).all()
    assert rows and rows[-1].analysis_source == "hybrid"


def test_risk_explanation_does_not_call_neutral_negative():
    from app.services.dashboard_analytics import _explain_risk

    out = _explain_risk({
        "contributions": {"negativity": 20.0, "inactivity": 0, "complaints": 0, "trend_drop": 0, "sustained_negative_bump": 0},
        "evidence": {"sentiment_score": 50},
        "confidence": {"messages_30d": 10},
    })
    assert out["top_factors"] == ["Neutral sentiment baseline (not negative) (20 pts)"]

    out = _explain_risk({
        "contributions": {"negativity": 36.0},
        "evidence": {"sentiment_score": 10},
        "confidence": {"messages_30d": 10},
    })
    assert out["top_factors"][0].startswith("Negative sentiment")

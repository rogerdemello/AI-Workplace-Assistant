"""Multi-language chat: detection, normalisation, catalogue, crisis, pipeline and endpoints."""

import pytest
from fastapi import status

from app.models.hr_alert import HrAlert
from app.services.chat import i18n_catalog as cat
from app.services.chat.language import (
    canonical_control_word,
    detect_language,
    normalise_slot_answer,
    normalise_to_english,
    resolve_language,
)
from app.services.safety.crisis import detect_crisis

DETECT_CASES = [
    ("I would like to apply for leave next week please", "en"),
    ("Quiero solicitar vacaciones para la próxima semana", "es"),
    ("¿Cuántos días de vacaciones me quedan?", "es"),
    ("Je voudrais poser un congé demain, merci", "fr"),
    ("Combien de jours de congés me restent-ils ?", "fr"),
    ("Ich möchte Urlaub beantragen, bitte", "de"),
    ("Wie viele Urlaubstage habe ich noch?", "de"),
    ("मुझे अगले हफ्ते छुट्टी चाहिए", "hi"),
    ("मला उद्या रजा पाहिजे आहे", "mr"),
    ("எனக்கு நாளை விடுப்பு வேண்டும்", "ta"),
    ("mujhe kal chhutti chahiye kya karna hoga", "hi"),
]


@pytest.mark.parametrize("text,code", DETECT_CASES)
def test_detect_language(text, code):
    assert detect_language(text).code == code


def test_hinglish_flagged_as_romanised():
    d = detect_language("mujhe kal chhutti chahiye, kaise apply karun")
    assert d.code == "hi" and d.romanised is True
    assert detect_language("मुझे छुट्टी चाहिए").romanised is False


@pytest.mark.parametrize("text", ["ok", "2026-05-01", "3pm", "", "   "])
def test_short_or_generic_text_is_undetermined(text):
    assert detect_language(text).code is None


def test_resolution_order_preference_then_detection_then_sticky():
    # Explicit preference wins for the reply; the message language still drives normalisation.
    d = resolve_language("Quiero vacaciones", preference="de")
    assert d.reply_language == "de" and d.message_language == "es" and d.source == "preference"
    # Auto follows the message.
    d = resolve_language("Quiero vacaciones", preference="auto")
    assert d.reply_language == "es" and d.source == "detected"
    # Ambiguous text keeps the previous language.
    d = resolve_language("ok", preference="auto", previous="fr")
    assert d.reply_language == "fr" and d.source == "sticky"
    assert resolve_language("ok").reply_language == "en"


NORMALISE_CASES = [
    ("Quiero solicitar vacaciones", "es", "apply leave"),
    ("¿Cuántos días de vacaciones me quedan?", "es", "leave balance"),
    ("Quiero presentar una queja", "es", "raise ticket"),
    ("Je voudrais poser un congé", "fr", "apply leave"),
    ("Combien de jours de congés restants", "fr", "leave balance"),
    ("Ich möchte Urlaub beantragen", "de", "apply leave"),
    ("Wie viele Urlaubstage habe ich", "de", "leave balance"),
    ("मुझे छुट्टी चाहिए", "hi", "apply leave"),
    ("कितनी छुट्टी बची है", "hi", "leave balance"),
    ("mujhe chhutti chahiye", "hi", "apply leave"),
    ("मला रजा पाहिजे", "mr", "apply leave"),
    ("எனக்கு விடுப்பு வேண்டும்", "ta", "apply leave"),
    ("necesito mi recibo de nómina", "es", "payslip"),
    ("Gehaltsabrechnung bitte", "de", "payslip"),
]


@pytest.mark.parametrize("text,lang,expected", NORMALISE_CASES)
def test_normalise_to_english(text, lang, expected):
    out, changed = normalise_to_english(text, lang)
    assert changed and expected in out


@pytest.mark.parametrize(
    "text,lang,word",
    [("Sí", "es", "yes"), ("oui", "fr", "yes"), ("Nein", "de", "no"), ("haan", "hi", "yes"), ("नहीं", "hi", "no"),
     ("annuler", "fr", "cancel"), ("abbrechen", "de", "cancel"), ("சரி", "ta", "yes"), ("नाही", "mr", "no")],
)
def test_control_words(text, lang, word):
    assert canonical_control_word(text, lang) == word
    assert normalise_slot_answer(text, lang)[0] in {word, "yes", "no"} or word == "cancel"


def test_slot_answers_and_relative_dates():
    assert normalise_slot_answer("enfermedad", "es")[0] == "sick"
    assert normalise_slot_answer("krank", "de")[0] == "sick"
    assert normalise_slot_answer("mañana", "es", "start_date")[0] == "tomorrow"
    # Free text slots are left alone.
    text = "Mi jefe me grita todos los días"
    assert normalise_slot_answer(text, "es", "issue") == (text, False)


# ---- catalogue --------------------------------------------------------------

ENGLISH_FIXED = [
    "What end date works?",
    "Noted 2026-05-01. What end date works?",
    "Which type of leave is this — paid, sick, work from home, or unpaid?",
    "Is this about a specific person or role? A name is fine.",
    "Do you want to keep this anonymous? (yes / no)",
    "I missed that message. Could you send it one more time?",
    "Okay, I've cancelled that leave request. Nothing was submitted. What else can I help with?",
    "You already have leave from 2026-05-01 to 2026-05-03. Do you still want to proceed?",
    "Done - I've shared this with HR (reference #ab12cd34).\nThey'll review it and get back to you.\nIf anything else comes up, you can tell me anytime.",
    "Done. I've escalated your ticket #ab12cd34 to critical priority and flagged it for immediate attention.",
    "You haven't taken any leave yet this year 🎉 You have **24 days** available. Want to apply for some?",
]


@pytest.mark.parametrize("lang", cat.LANGS)
@pytest.mark.parametrize("text", ENGLISH_FIXED)
def test_fixed_replies_are_translated(text, lang):
    out = cat.localize_reply(text, lang)
    assert out != text
    # Identifiers and dates pass through untouched.
    for token in ("2026-05-01", "ab12cd34", "24"):
        if token in text:
            assert token in out


def test_leave_confirm_and_done_and_balance_templates():
    confirm = (
        "Want me to submit this leave request? From 2026-05-01 to 2026-05-03 Type: sick Reason: fever "
        "Say yes to confirm or no to make changes."
    )
    es = cat.localize_reply(confirm, "es")
    assert "2026-05-01" in es and "2026-05-03" in es and "fever" in es and "Say yes" not in es
    done = "Done! 3-day sick leave from 2026-05-01 to 2026-05-03 submitted. Your manager will review it soon. 🗓️ Take care and get well soon. 🩹"
    de = cat.localize_reply(done, "de")
    assert "Krankheit" in de and "gute Besserung" in de
    used = "You've used **5 of 24 days** so far this year, leaving **19 days** to go. (1 leave request still pending approval)"
    assert "**19" in cat.localize_reply(used, "fr")


def test_policy_no_match_translated_but_sources_untouched():
    from app.services.rag.rag_orchestrator import NO_MATCH_ANSWER

    assert cat.localize_reply(NO_MATCH_ANSWER, "hi") != NO_MATCH_ANSWER
    cited = "From Leave Policy 2026.pdf: Employees get 24 days. [Source 1]\n\nSources:\n- Leave Policy 2026.pdf"
    assert cat.localize_reply(cited, "es") == cited


def test_unknown_text_and_english_pass_through():
    assert cat.localize_reply("Some model written answer", "fr") == "Some model written answer"
    assert cat.localize_reply("What end date works?", "en") == "What end date works?"


# ---- crisis -----------------------------------------------------------------

CRISIS_I18N = [
    "quiero morir, ya no puedo más",
    "Quiero quitarme la vida",
    "no quiero vivir más",
    "je veux mourir",
    "j'ai envie de mourir",
    "Je pense à me suicider",
    "je ne veux plus vivre",
    "Ich will sterben",
    "Ich möchte mich umbringen",
    "Ich habe Suizidgedanken",
    "ich will nicht mehr leben",
    "मैं मरना चाहता हूँ",
    "मुझे आत्महत्या के विचार आ रहे हैं",
    "मैं जीना नहीं चाहती",
    "मला मरावेसे वाटते",
    "मला जगायचं नाही",
    "எனக்கு தற்கொலை எண்ணம் வருகிறது",
    "நான் சாக வேண்டும்",
    "வாழ விரும்பவில்லை",
]
BENIGN_I18N = [
    "no quiero morir, solo necesito vacaciones",
    "¿Cuál es la política de prevención del suicidio?",
    "Quiero solicitar vacaciones",
    "Je veux poser un congé",
    "Ich will Urlaub beantragen",
    "ich will nicht sterben",
    "मुझे छुट्टी चाहिए",
    "मला रजा पाहिजे",
    "எனக்கு விடுப்பு வேண்டும்",
    "Suizidprävention Richtlinie",
]


@pytest.mark.parametrize("text", CRISIS_I18N)
def test_crisis_detected_in_all_languages(text):
    assert detect_crisis(text) is not None, text


@pytest.mark.parametrize("text", BENIGN_I18N)
def test_crisis_not_triggered_by_benign_text(text):
    assert detect_crisis(text) is None, text


@pytest.mark.parametrize("lang", ["hi", "es", "fr", "de", "mr", "ta"])
def test_crisis_text_has_local_helpline_and_hr_note(lang):
    from app.services.safety.crisis import crisis_response_text

    text = crisis_response_text(hr_notified=True, language=lang)
    expected = {"hi": "14416", "mr": "14416", "ta": "14416", "es": "024", "fr": "3114", "de": "0800 111 0 111"}[lang]
    assert expected in text and "112" in text
    assert len(text) > 300


@pytest.mark.parametrize(
    "message,expected",
    [("quiero morir", "024"), ("je veux mourir", "3114"), ("Ich will sterben", "0800 111"),
     ("मैं मरना चाहता हूँ", "14416"), ("நான் சாக வேண்டும்", "14416")],
)
def test_chat_crisis_reply_in_user_language(client, db, auth_headers, message, expected):
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": message})
    assert r.status_code == status.HTTP_200_OK
    body = r.json()
    assert body["intent"] == "crisis_support" and body["sentiment"] == "negative"
    assert expected in body["response"]
    assert body["language"] in {"es", "fr", "de", "hi", "ta"}
    assert db.query(HrAlert).filter(HrAlert.alert_type == "crisis_self_harm").count() == 1
    assert message not in (db.query(HrAlert).first().body or "")

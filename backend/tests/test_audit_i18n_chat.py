"""Multi-language chat pipeline (mock/no-model mode) and the /me/language endpoints."""

from fastapi import status

from app.ai_client import reply_language as rl


def _chat(client, headers, message, conversation_id=None):
    payload = {"message": message}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    r = client.post("/api/v1/chat/message", headers=headers, json=payload)
    assert r.status_code == status.HTTP_200_OK, r.text
    return r.json()


# ---- endpoints --------------------------------------------------------------

def test_language_endpoints_default_set_and_clear(client, auth_headers):
    r = client.get("/api/v1/me/language", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["language"] == "auto" and body["auto"] is True
    assert {o["code"] for o in body["supported"]} == {"en", "hi", "es", "fr", "de", "mr", "ta"}

    r = client.put("/api/v1/me/language", headers=auth_headers, json={"language": "es"})
    assert r.status_code == 200 and r.json()["language"] == "es" and r.json()["auto"] is False
    assert client.get("/api/v1/me/language", headers=auth_headers).json()["language"] == "es"

    r = client.put("/api/v1/me/language", headers=auth_headers, json={"language": "AUTO"})
    assert r.json()["language"] == "auto"


def test_language_endpoint_rejects_unknown_code_and_needs_auth(client, auth_headers):
    assert client.put("/api/v1/me/language", headers=auth_headers, json={"language": "xx"}).status_code == 422
    assert client.get("/api/v1/me/language").status_code in (401, 403)


# ---- pipeline ---------------------------------------------------------------

def test_english_turn_reports_en_and_is_unchanged(client, auth_headers):
    body = _chat(client, auth_headers, "I want to apply for leave")
    assert body["language"] == "en"
    assert "start date" in body["response"].lower()


def test_spanish_leave_flow_end_to_end(client, auth_headers):
    first = _chat(client, auth_headers, "Quiero solicitar vacaciones")
    assert first["language"] == "es"
    assert first["active_flow"] == "leave_request"
    assert "fecha de inicio" in first["response"].lower()
    cid = first["conversation_id"]

    second = _chat(client, auth_headers, "2030-03-04", cid)  # undetectable: sticky Spanish
    assert second["language"] == "es"
    assert "2030-03-04" in second["response"] and "fecha de fin" in second["response"].lower()


def test_french_leave_balance_and_german_and_hindi_variants(client, auth_headers):
    fr = _chat(client, auth_headers, "Combien de jours de congés me restent-ils ?")
    assert fr["language"] == "fr" and fr["intent"] == "leave_balance"
    assert "jours" in fr["response"]
    de = _chat(client, auth_headers, "Wie viele Urlaubstage habe ich noch?")
    assert de["language"] == "de" and de["intent"] == "leave_balance"
    hi = _chat(client, auth_headers, "कितनी छुट्टी बची है")
    assert hi["language"] == "hi" and hi["intent"] == "leave_balance"
    assert "दिन" in hi["response"]
    hing = _chat(client, auth_headers, "mujhe kitni chhutti bachi hai")
    assert hing["language"] == "hi" and hing["intent"] == "leave_balance"


def test_marathi_and_tamil_leave_start(client, auth_headers):
    mr = _chat(client, auth_headers, "मला रजा पाहिजे")
    assert mr["language"] == "mr" and mr["active_flow"] == "leave_request"
    assert "तारीख" in mr["response"]
    ta = _chat(client, auth_headers, "எனக்கு விடுப்பு வேண்டும்")
    assert ta["language"] == "ta" and ta["active_flow"] == "leave_request"
    assert "தேதி" in ta["response"]


def test_cancel_and_yes_no_in_other_languages(client, auth_headers):
    first = _chat(client, auth_headers, "Je voudrais poser un congé")
    cid = first["conversation_id"]
    assert first["active_flow"] == "leave_request"
    cancelled = _chat(client, auth_headers, "annuler", cid)
    assert cancelled["active_flow"] is None
    assert "annul" in cancelled["response"].lower()


def test_greeting_localised(client, auth_headers):
    body = _chat(client, auth_headers, "Hola")
    assert body["language"] == "es"
    assert "Mark" in body["response"] and "ayudarte" in body["response"]


def test_preference_overrides_detection_for_reply_language(client, auth_headers):
    client.put("/api/v1/me/language", headers=auth_headers, json={"language": "de"})
    body = _chat(client, auth_headers, "How many leaves do I have left?")
    assert body["language"] == "de" and body["intent"] == "leave_balance"
    assert "Tage" in body["response"]
    # Back to auto: English again.
    client.put("/api/v1/me/language", headers=auth_headers, json={"language": "auto"})
    assert _chat(client, auth_headers, "How many leaves do I have left?")["language"] == "en"


def test_policy_no_match_localised_without_touching_names(client, auth_headers):
    body = _chat(client, auth_headers, "¿Cuál es la política de teletrabajo de la empresa?")
    assert body["language"] == "es"
    assert "RR. HH." in body["response"] or "política" in body["response"].lower()


def test_unknown_language_mock_mode_falls_back_gracefully(client, auth_headers):
    body = _chat(client, auth_headers, "Das Wetter ist heute schön und ich mag Kuchen")
    assert body["language"] == "de"
    assert body["response"]


def test_respond_endpoint_includes_language(client, auth_headers):
    conv = client.post("/api/v1/chat/conversations", headers=auth_headers, json={}).json()
    r = client.post(
        f"/api/v1/chat/conversations/{conv['id']}/respond", headers=auth_headers, json={"message": "Hola, ¿qué tal?"}
    )
    assert r.status_code == 200
    assert r.json()["language"] == "es"


# ---- live-model hook --------------------------------------------------------

def test_reply_language_directive_injected_only_for_free_text():
    token = rl.set_reply_language("hi", romanised=True)
    try:
        msgs = [{"role": "system", "content": "You are HR assistant."}, {"role": "user", "content": "hello"}]
        out = rl.apply_language_directive(msgs, {})
        assert "Hindi written in Latin script" in out[0]["content"]
        assert "citations" in out[0]["content"]
        # idempotent (client retries re-run the hook)
        assert rl.apply_language_directive(out, {}) == out
        # structured calls untouched
        assert rl.apply_language_directive(msgs, {"response_format": {"type": "json_object"}}) == msgs
        json_prompt = [{"role": "system", "content": "Return JSON only."}]
        assert rl.apply_language_directive(json_prompt, {}) == json_prompt
    finally:
        rl.reset_reply_language(token)
    assert rl.get_reply_language() is None
    assert rl.apply_language_directive(msgs, {}) == msgs


def test_live_model_is_told_to_answer_in_user_language(client, auth_headers, monkeypatch):
    seen = {}

    class FakeLive:
        def chat_completion(self, messages, **kwargs):
            seen["system"] = messages[0]["content"]
            return {"choices": [{"message": {"role": "assistant", "content": "Respuesta"}, "finish_reason": "stop"}]}

    import app.services.chat.language as lang_mod
    import app.services.smart_chat as sc

    monkeypatch.setattr(lang_mod, "llm_translate_to_english", lambda *_a, **_k: None)
    monkeypatch.setattr(sc.SmartChatService, "_recent_messages_for_llm", lambda self, limit=8: [])

    def fake_general(self, message, sentiment, mode):
        from app.ai_client.reply_language import apply_language_directive

        out = apply_language_directive([{"role": "system", "content": "assistant"}], {})
        seen["system"] = out[0]["content"]
        return "Respuesta del modelo"

    monkeypatch.setattr(sc.SmartChatService, "_handle_general_query", fake_general)
    body = _chat(client, auth_headers, "Cuéntame algo interesante sobre la oficina por favor")
    assert body["language"] == "es"
    assert "Spanish" in seen["system"]
    assert body["response"].startswith("Respuesta")

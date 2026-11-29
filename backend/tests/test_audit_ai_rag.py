"""Regression tests: RAG empty/no-hit path, honest answers, citations, persisted embeddings, cache invalidation."""

import io

import pytest

from app.models.document import Document, DocumentChunk, DocumentChunkEmbedding
from app.models.ticket import Ticket


@pytest.fixture
def mock_ai(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "AI_USE_MOCK", True)
    monkeypatch.setattr(settings, "FAST_CHAT_MODE", False)


def _add_doc(db, user, title, text):
    doc = Document(title=title, file_path="/tmp/x.docx", uploaded_by=user.id, is_active=True)
    db.add(doc)
    db.flush()
    db.add(DocumentChunk(document_id=doc.id, chunk_index=0, content=text, embedding_id="e"))
    db.commit()
    return doc


def _docx_bytes(paragraphs):
    from docx import Document as Docx

    d = Docx()
    for p in paragraphs:
        d.add_paragraph(p)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_no_fabricated_fallback_summaries_left():
    import app.services.rag_retrieve as mod

    assert not hasattr(mod, "FALLBACK_SUMMARIES")


def test_empty_kb_search_with_answer_is_honest_not_keyerror(client, auth_headers, mock_ai):
    r = client.post("/api/v1/rag/search-with-answer", headers=auth_headers, params={"query": "remote work policy"})
    assert r.status_code == 200
    body = r.json()
    assert body.get("error") is None
    assert body["source"] == "no_match"
    assert body["no_answer"] is True and body["knowledge_base_empty"] is True
    assert "No policy documents" in body["answer"]
    assert body["citations"] == []


def test_chat_policy_question_empty_kb_then_hr_handoff(client, db, test_user, auth_headers, mock_ai):
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "What is our remote work policy?"})
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "policy_query"
    text = body["response"].lower()
    assert "no policy documents" in text or "couldn't find" in text
    assert "give me a moment" not in text
    assert "retirement plans" not in text and "wellness stipends" not in text
    cid = body["conversation_id"]
    # follow-up "yes" raises a ticket with HR
    r2 = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "yes", "conversation_id": cid})
    assert r2.status_code == 200
    assert "asked hr" in r2.json()["response"].lower()
    t = db.query(Ticket).filter(Ticket.user_id == test_user.id).all()
    assert len(t) == 1 and "remote work policy" in t[0].query.lower()


def test_grounded_answer_keeps_citations_in_chat(client, db, test_user, auth_headers, mock_ai):
    _add_doc(
        db, test_user, "Sick Leave Policy",
        "Sick leave: every employee receives 12 days of paid sick leave per calendar year. "
        "A doctor's note is required for absences longer than 2 consecutive days.",
    )
    r = client.post("/api/v1/chat/message", headers=auth_headers, json={"message": "How many days of sick leave do I get?"})
    assert r.status_code == 200
    resp = r.json()["response"]
    assert "12 days" in resp
    assert "Sources:" in resp
    assert "Sick Leave Policy (chunk 1)" in resp


def test_out_of_scope_question_is_not_answered_from_unrelated_chunk(db, test_user, mock_ai):
    from app.services.rag.rag_orchestrator import RAGOrchestrator

    _add_doc(db, test_user, "Sick Leave Policy", "Sick leave: every employee receives 12 days of paid sick leave per year.")
    out = RAGOrchestrator(db, use_mock=True).ask("What is on the cafeteria menu on Friday?")
    assert out["no_answer"] is True
    assert out["citations"] == []
    assert out["knowledge_base_empty"] is False
    assert "couldn't find" in out["answer"].lower()


def test_ingest_persists_embeddings_and_search_does_not_reembed(client, db, hr_auth_headers, mock_ai):
    files = {"file": ("handbook.docx", _docx_bytes([
        "Remote work: employees may work remotely up to two days per week with manager approval.",
        "Equipment: the company provides a laptop and monitor for remote work.",
    ]), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    r = client.post("/api/v1/rag/documents", headers=hr_auth_headers, files=files, params={"title": "Handbook"})
    assert r.status_code == 200, r.text
    chunks = db.query(DocumentChunk).count()
    assert chunks >= 1
    assert db.query(DocumentChunkEmbedding).count() == chunks

    from app.services.rag_retrieve import RAGRetrieveService

    svc = RAGRetrieveService(db, use_mock=True)
    calls = []
    real = svc.ai_client.embeddings
    svc.ai_client.embeddings = lambda text, engine=None: (calls.append(text), real(text))[1]
    res1 = svc.search("remote work two days per week")
    res2 = svc.search("equipment laptop for remote work")
    assert res1 and res2
    assert len(calls) == 2  # one per query, none per chunk
    assert res1[0]["source"] == "Handbook (chunk 1)"


def test_cache_invalidated_on_toggle_delete_upload(client, db, test_user, hr_auth_headers, monkeypatch, mock_ai):
    from app.api.v1 import rag as rag_api
    import app.services.rag_ingest as ingest_mod

    calls = []
    monkeypatch.setattr(rag_api, "invalidate_rag_cache", lambda: calls.append("api"))
    monkeypatch.setattr(ingest_mod, "invalidate_rag_cache", lambda: calls.append("ingest"))

    doc = _add_doc(db, test_user, "Policy A", "Alpha beta gamma delta epsilon policy text about parking.")
    r = client.patch(f"/api/v1/rag/documents/{doc.id}/active", headers=hr_auth_headers, params={"is_active": "false"})
    assert r.status_code == 200
    assert calls == ["api"]
    r = client.delete(f"/api/v1/rag/documents/{doc.id}", headers=hr_auth_headers)
    assert r.status_code == 200
    assert calls == ["api", "api"]
    files = {"file": ("p.docx", _docx_bytes(["Parking: visitors park in lot B."]), "application/octet-stream")}
    r = client.post("/api/v1/rag/documents", headers=hr_auth_headers, files=files, params={"title": "P"})
    assert r.status_code == 200
    assert "ingest" in calls


def test_deactivated_document_is_not_retrieved(client, db, test_user, hr_auth_headers, mock_ai):
    from app.services.rag_retrieve import RAGRetrieveService

    doc = _add_doc(db, test_user, "Parking Policy", "Parking: employees park in lot B with a valid permit sticker.")
    assert RAGRetrieveService(db, use_mock=True).search("where do employees park parking permit")
    client.patch(f"/api/v1/rag/documents/{doc.id}/active", headers=hr_auth_headers, params={"is_active": "false"})
    assert RAGRetrieveService(db, use_mock=True).search("where do employees park parking permit") == []


def test_invalid_source_tags_are_stripped():
    from app.services.rag.rag_orchestrator import RAGOrchestrator

    out = RAGOrchestrator._clean_source_tags("Twelve days [Source 1]. Also [Source 7] maybe.", 2)
    assert "[Source 1]" in out and "[Source 7]" not in out


def test_rag_endpoint_does_not_leak_exception_text(client, auth_headers, monkeypatch):
    from app.api.v1 import rag as rag_api

    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("secret-internal-detail")

    monkeypatch.setattr(rag_api, "RAGRetrieveService", Boom)
    r = client.post("/api/v1/rag/search-with-answer", headers=auth_headers, params={"query": "leave policy"})
    assert r.status_code == 200
    assert "secret-internal-detail" not in r.text

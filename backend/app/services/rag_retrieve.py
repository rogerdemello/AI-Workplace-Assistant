import hashlib
import re
import numpy as np
from typing import List, Dict, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import func
import logging

from ..models.document import Document, DocumentChunk, DocumentChunkEmbedding
from ..ai_client import get_ai_client
from ..cache import get_cached, set_cached, invalidate_pattern
from ..config import settings

# Default blended-score gate. Callers may pass an explicit threshold; ``None`` means
# "use settings.RAG_MIN_SCORE". The blended score is 0.7*cosine + 0.3*keyword, and the
# keyword part is zeroed for chunks with no query-term overlap, so an unrelated chunk
# cannot ride in on a high baseline cosine alone.
SIMILARITY_THRESHOLD = 0.7  # legacy constant (API default); real default: RAG_MIN_SCORE
TOP_K = 3
RETRIEVAL_CACHE_TTL = 300
KEYWORD_FALLBACK_THRESHOLD = 0.15
# Chunk text embedded per chunk (characters). Whole chunk, with a sane upper bound.
EMBED_MAX_CHARS = 6000
RAG_CACHE_PATTERN = "rag:*"

logger = logging.getLogger(__name__)

_BM25_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")
_BM25_STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "must", "shall", "can", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "and", "or", "but",
    "if", "to", "this", "that", "these", "those", "it", "its",
}


# Words that appear in nearly every policy question and say nothing about the topic.
_GENERIC_QUERY_WORDS = {
    "policy", "policies", "company", "please", "tell", "know", "about", "need", "want",
    "have", "get", "give", "show", "explain", "details", "information", "info", "rules",
    "rule", "work", "employee", "employees", "hr",
}


def _jsonable(items: List[Dict]) -> List[Dict]:
    out = []
    for item in items:
        copy = dict(item)
        ts = copy.get("document_updated_at")
        if hasattr(ts, "isoformat"):
            copy["document_updated_at"] = ts.isoformat()
        out.append(copy)
    return out


def invalidate_rag_cache() -> None:
    """Drop every cached retrieval result. Call on upload / toggle / delete."""
    try:
        invalidate_pattern(RAG_CACHE_PATTERN)
    except Exception:  # cache is best-effort
        logger.debug("RAG cache invalidation skipped", exc_info=True)


def _normalise_scores(scores: List[float]) -> List[float]:
    """Map raw BM25 scores onto 0..1, tolerating negative values.

    BM25 IDF is negative for a term present in every document, so on a small
    corpus a genuine match can score below zero. Min-max keeps the ranking and
    still marks a lone matching chunk as relevant; an all-zero corpus (no query
    term present anywhere) stays at zero so nothing is falsely retrieved.
    """
    if not scores:
        return []
    top = max(scores)
    bottom = min(scores)
    if top > bottom:
        span = top - bottom
        return [(s - bottom) / span for s in scores]
    # Every chunk scored identically: either all matched equally, or none did.
    return [0.0 if top == 0 else 1.0 for _ in scores]


def _bm25_tokenize(text: str) -> List[str]:
    return [
        tok
        for tok in (m.group(0).lower() for m in _BM25_TOKEN_RE.finditer(text or ""))
        if tok not in _BM25_STOP_WORDS
    ]

class RAGRetrieveService:
    def __init__(self, db: Session, use_mock: bool = False):
        self.db = db
        self.ai_client = get_ai_client(use_mock=use_mock)
        self._chunk_cache = {}
    
    def _get_active_chunks(self) -> List[DocumentChunk]:
        # Read straight from the DB: toggling or deleting a document must take
        # effect immediately (a cached id list used to keep serving deactivated
        # documents for up to an hour).
        return (
            self.db.query(DocumentChunk)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.is_active == True)  # noqa: E712
            .all()
        )

    def has_active_documents(self) -> bool:
        return (
            self.db.query(Document.id).filter(Document.is_active == True).first()  # noqa: E712
            is not None
        )

    def search(
        self,
        query: str,
        top_k: int = TOP_K,
        threshold: Optional[float] = None,
    ) -> List[Dict]:
        if threshold is None:
            threshold = float(settings.RAG_MIN_SCORE)
        query_hash = hashlib.md5(f"{query}:{top_k}:{threshold}".encode("utf-8")).hexdigest()
        cache_key = f"rag:search:{query_hash}"
        cached_result = get_cached(cache_key)

        if cached_result is not None:
            return cached_result

        chunks = self._get_active_chunks()
        if not chunks:
            return []

        query_embedding: Optional[List[float]] = None
        embedding_available = True
        try:
            if settings.AI_USE_MOCK and not getattr(settings, "TESTING", False):
                # Stub embeddings carry no semantics; rank on keywords alone in demo mode.
                raise RuntimeError("AI_USE_MOCK: semantic embeddings unavailable")
            query_embedding = self.ai_client.embeddings(query)
        except Exception as exc:
            embedding_available = False
            logger.warning(
                "RAG embedding unavailable; falling back to keyword retrieval only: %s",
                exc,
            )

        keyword_scores = self._bm25_scores(query, chunks)
        normalised_kw = _normalise_scores(keyword_scores)
        query_terms = {t for t in _bm25_tokenize(query) if t not in _GENERIC_QUERY_WORDS}

        results = []
        for idx, chunk in enumerate(chunks):
            chunk_terms = set(_bm25_tokenize(chunk.content))
            overlap = len(query_terms & chunk_terms)
            keyword_sim = normalised_kw[idx] if (overlap > 0 or not query_terms) else 0.0
            if not query_terms:
                keyword_sim = 0.0

            vector_sim = 0.0
            if embedding_available and query_embedding is not None:
                chunk_embedding = self._get_chunk_embedding(chunk)
                if chunk_embedding is not None and len(chunk_embedding) == len(query_embedding):
                    vector_sim = self._cosine_similarity(query_embedding, chunk_embedding)

            similarity = (0.7 * vector_sim) + (0.3 * keyword_sim)
            if not embedding_available:
                similarity = keyword_sim

            effective_threshold = threshold if embedding_available else min(threshold, KEYWORD_FALLBACK_THRESHOLD)
            # Relevance gate: a chunk must share at least one topical term with the
            # question, or be a very strong semantic match on its own.
            if query_terms and overlap == 0 and vector_sim < 0.8:
                continue
            if similarity >= effective_threshold:
                doc = chunk.document
                results.append({
                    "chunk_id": str(chunk.id),
                    "document_id": str(chunk.document_id),
                    "document_title": doc.title,
                    "document_updated_at": doc.updated_at,
                    "content": chunk.content,
                    "chunk_index": chunk.chunk_index,
                    "score": round(similarity, 4),
                    "vector_score": round(vector_sim, 4),
                    "keyword_score": round(keyword_sim, 4),
                    "source": f"{doc.title} (chunk {chunk.chunk_index + 1})"
                })

        results.sort(key=lambda x: x["score"], reverse=True)
        final_results = results[:top_k]

        # Only cache hits: caching an empty answer would hide a document that is
        # uploaded a moment later if invalidation is unavailable.
        if final_results:
            set_cached(cache_key, _jsonable(final_results), RETRIEVAL_CACHE_TTL)

        return final_results

    def _bm25_scores(self, query: str, chunks: List[DocumentChunk]) -> List[float]:
        """BM25 score per chunk for ``query``. Falls back to naive overlap if
        the optional ``rank_bm25`` package isn't installed."""
        if len(chunks) < 20:
            # BM25's IDF degenerates on tiny corpora (terms in half the docs score ~0 or
            # negative), so rank small knowledge bases by term overlap instead.
            return [self._keyword_similarity(query, chunk.content) for chunk in chunks]
        try:
            from rank_bm25 import BM25Okapi  # type: ignore
        except ImportError:
            logger.info("rank_bm25 not installed; using naive overlap for keyword score")
            return [self._keyword_similarity(query, chunk.content) for chunk in chunks]

        corpus = [_bm25_tokenize(chunk.content) for chunk in chunks]
        if not any(corpus):
            return [0.0 for _ in chunks]
        bm25 = BM25Okapi(corpus)
        query_tokens = _bm25_tokenize(query)
        if not query_tokens:
            return [0.0 for _ in chunks]
        return list(bm25.get_scores(query_tokens))

    def search_with_citations(self, query: str) -> Dict:
        """Grounded answer with citations (delegates to the RAG orchestrator)."""
        from .rag.rag_orchestrator import RAGOrchestrator

        return RAGOrchestrator(self.db, retrieve_service=self).ask(query)

    def _get_chunk_embedding(self, chunk: DocumentChunk) -> Optional[List[float]]:
        """Persisted embedding for a chunk; computed once and stored when missing.

        New chunks get their vector at ingest (see RAGIngestService). Chunks that
        predate that (or whose embedding call failed at ingest) are backfilled
        lazily here, then never embedded again.
        """
        try:
            row = chunk.embedding_row
        except Exception:
            row = None
        if row is not None and row.vector:
            return list(row.vector)
        try:
            vector = self.ai_client.embeddings((chunk.content or "")[:EMBED_MAX_CHARS])
        except Exception:
            return None
        if vector:
            try:
                self.db.add(DocumentChunkEmbedding(
                    chunk_id=chunk.id,
                    model=getattr(self.ai_client, "deployment", None),
                    dimensions=len(vector),
                    vector=list(vector),
                ))
                self.db.commit()
            except Exception:
                logger.warning("Could not persist chunk embedding", exc_info=True)
                self.db.rollback()
        return vector

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        if not vec1 or not vec2:
            return 0.0
        
        v1 = np.array(vec1)
        v2 = np.array(vec2)
        
        dot_product = np.dot(v1, v2)
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return float(dot_product / (norm1 * norm2))
    
    def _keyword_similarity(self, query: str, content: str) -> float:
        query_words = set(query.lower().split())
        content_words = set(content.lower().split())
        
        if not query_words or not content_words:
            return 0.0
        
        stop_words = {
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
            'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
            'would', 'could', 'should', 'may', 'might', 'must', 'shall',
            'can', 'need', 'dare', 'ought', 'used', 'to', 'of', 'in',
            'for', 'on', 'with', 'at', 'by', 'from', 'as', 'into',
            'through', 'during', 'before', 'after', 'above', 'below',
            'between', 'under', 'again', 'further', 'then', 'once',
            'here', 'there', 'when', 'where', 'why', 'how', 'all',
            'each', 'few', 'more', 'most', 'other', 'some', 'such',
            'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than',
            'too', 'very', 'just', 'and', 'but', 'if', 'or', 'because',
            'until', 'while', 'what', 'which', 'who', 'whom', 'this',
            'that', 'these', 'those', 'am', 'i', 'me', 'my', 'myself',
            'we', 'our', 'ours', 'ourselves', 'you', 'your', 'yours',
            'yourself', 'yourselves', 'he', 'him', 'his', 'himself',
            'she', 'her', 'hers', 'herself', 'it', 'its', 'itself',
            'they', 'them', 'their', 'theirs', 'themselves'
        }
        
        query_keywords = query_words - stop_words
        content_keywords = content_words - stop_words
        
        if not query_keywords:
            return 0.0
        
        overlap = len(query_keywords & content_keywords)
        return overlap / len(query_keywords)


def calculate_cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    if not vec1 or not vec2:
        return 0.0
    
    v1 = np.array(vec1)
    v2 = np.array(vec2)
    
    dot_product = np.dot(v1, v2)
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    return float(dot_product / (norm1 * norm2))

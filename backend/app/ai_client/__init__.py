"""Model client factory: one place that decides mock vs. Azure OpenAI vs. plain OpenAI.

``is_live()`` is the single definition of "a real model is configured"; chat,
sentiment, tickets and /readyz should all use it.

Selection (``AI_PROVIDER``):

* ``mock``   - deterministic in-process stub (also forced by ``AI_USE_MOCK=true``).
* ``azure``  - Azure OpenAI (AZURE_OPENAI_API_KEY / ENDPOINT / DEPLOYMENT).
* ``openai`` - plain OpenAI or an OpenAI-compatible server (OPENAI_API_KEY,
  OPENAI_MODEL, optional OPENAI_BASE_URL).
* ``auto``   (default) - Azure when its credentials look real; otherwise OpenAI when
  OPENAI_API_KEY is set; otherwise Azure (which then simply fails fast and every
  caller degrades to its non-model fallback). The stub is never picked implicitly.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Tuple

from ..config import settings
from .client import AzureOpenAIClient, OpenAIClient
from .mock import MockAzureOpenAIClient

_PLACEHOLDER_KEYS = {"", "mock-key", "test-api-key", "your-azure-openai-api-key", "your-openai-api-key", "changeme"}

_cache: Dict[Tuple, Any] = {}
_cache_lock = threading.Lock()


def _azure_usable() -> bool:
    key = (settings.AZURE_OPENAI_API_KEY or "").strip()
    ep = (settings.AZURE_OPENAI_ENDPOINT or "").strip()
    if not key or not ep or key.lower() in _PLACEHOLDER_KEYS:
        return False
    if "mock.openai.azure.com" in ep.lower() or ep.lower().startswith("https://mock."):
        return False
    return True


def _openai_usable() -> bool:
    return (settings.OPENAI_API_KEY or "").strip().lower() not in _PLACEHOLDER_KEYS


def resolve_provider(use_mock: bool = False) -> str:
    """Return "mock" | "azure" | "openai" for the current configuration."""
    if use_mock or getattr(settings, "AI_USE_MOCK", False):
        return "mock"
    choice = (getattr(settings, "AI_PROVIDER", "auto") or "auto").strip().lower()
    if choice in {"mock", "azure", "openai"}:
        return choice
    if _azure_usable():
        return "azure"
    if _openai_usable():
        return "openai"
    return "azure"


def is_live() -> bool:
    """True when real model credentials are configured and the stub is not forced."""
    provider = resolve_provider()
    if provider == "mock":
        return False
    return _azure_usable() if provider == "azure" else _openai_usable()


def get_ai_client(use_mock: bool = False):
    # AI_USE_MOCK makes the stub reachable by configuration, not just by callers
    # that pass use_mock. Browser e2e runs need it: without a real endpoint every
    # model call burns its full retry timeout before falling back.
    provider = resolve_provider(use_mock)
    if provider == "mock":
        return MockAzureOpenAIClient()

    if provider == "openai":
        key = ("openai", settings.OPENAI_API_KEY, settings.OPENAI_BASE_URL, settings.OPENAI_MODEL,
               settings.AI_REQUEST_TIMEOUT_SECONDS, settings.AI_MAX_RETRIES)
        factory = lambda: OpenAIClient()  # noqa: E731
    else:
        key = ("azure", settings.AZURE_OPENAI_API_KEY, settings.AZURE_OPENAI_ENDPOINT,
               settings.AZURE_OPENAI_DEPLOYMENT, settings.AZURE_OPENAI_API_VERSION,
               settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT, settings.AI_REQUEST_TIMEOUT_SECONDS,
               settings.AI_MAX_RETRIES)
        factory = lambda: AzureOpenAIClient(  # noqa: E731
            api_key=settings.AZURE_OPENAI_API_KEY,
            endpoint=settings.AZURE_OPENAI_ENDPOINT,
            deployment=settings.AZURE_OPENAI_DEPLOYMENT,
            api_version=settings.AZURE_OPENAI_API_VERSION,
        )
    # One SDK client (and HTTP pool) per configuration, not one per request.
    with _cache_lock:
        client = _cache.get(key)
        if client is None:
            client = factory()
            _cache[key] = client
        return client


def fast_model_name() -> str | None:
    """Optional cheaper model/deployment for streamed general chat."""
    if resolve_provider() == "openai":
        return (settings.OPENAI_FAST_MODEL or "").strip() or None
    return (settings.AZURE_OPENAI_FAST_DEPLOYMENT or "").strip() or None


__all__ = [
    "AzureOpenAIClient",
    "OpenAIClient",
    "MockAzureOpenAIClient",
    "get_ai_client",
    "is_live",
    "resolve_provider",
    "fast_model_name",
]

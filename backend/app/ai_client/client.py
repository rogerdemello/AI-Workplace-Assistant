"""OpenAI-compatible chat/embedding clients (Azure OpenAI and plain OpenAI).

Both providers share one implementation; they differ only in how the SDK client is
built. Concerns handled here so call sites do not have to:

* hard request timeout and bounded retries (``AI_REQUEST_TIMEOUT_SECONDS``,
  ``AI_MAX_RETRIES``) instead of the SDK default of 600 s;
* newer / reasoning models (o-series, gpt-5 family) reject ``max_tokens`` and a
  non-default ``temperature``: we send ``max_completion_tokens`` and drop the
  temperature for them, and learn the same adjustment at runtime if a deployment
  with an unfamiliar name rejects the parameters;
* embeddings model/deployment taken from Settings, never from ``os.getenv``.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Iterator, List, Optional

from openai import AzureOpenAI, OpenAI
from openai.types.chat import ChatCompletionMessageParam
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ..config import settings

logger = logging.getLogger(__name__)

# Model/deployment names that need the "new" parameter style.
_REASONING_MODEL_RE = re.compile(r"(^|[/:_-])(o\d|gpt-?5|o-series)", re.IGNORECASE)


def _retry_attempts() -> int:
    return max(1, int(getattr(settings, "AZURE_OPENAI_RETRY_ATTEMPTS", 1) or 1))


def uses_reasoning_params(model: str) -> bool:
    """True when ``model`` should get max_completion_tokens and no temperature."""
    return bool(_REASONING_MODEL_RE.search(model or ""))


class _OpenAICompatClient:
    provider = "openai"

    def __init__(self) -> None:
        self.client: Any = None
        self.deployment: str = ""
        self.embedding_deployment: str = ""
        # Per-model parameter quirks learned at runtime.
        self._reasoning_models: set[str] = set()

    # -- parameter shaping -------------------------------------------------
    def _shape_params(self, model: str, temperature: Optional[float], max_tokens: Optional[int], kwargs: Dict[str, Any]) -> Dict[str, Any]:
        params: Dict[str, Any] = dict(kwargs)
        if uses_reasoning_params(model) or model in self._reasoning_models:
            if max_tokens is not None:
                # Reasoning models spend part of the budget thinking; leave headroom.
                params["max_completion_tokens"] = max(int(max_tokens), 512)
        else:
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            if temperature is not None:
                params["temperature"] = temperature
        return params

    @staticmethod
    def _is_param_rejection(exc: Exception) -> bool:
        msg = str(exc).lower()
        return ("max_tokens" in msg or "max_completion_tokens" in msg or "temperature" in msg) and (
            "unsupported" in msg or "not supported" in msg or "invalid" in msg
        )

    @staticmethod
    def _redact_messages(messages: List[ChatCompletionMessageParam]) -> List[ChatCompletionMessageParam]:
        """Mask Aadhaar/PAN/card/... in user and assistant turns before they leave the process."""
        if not getattr(settings, "AI_REDACT_PII", True):
            return messages
        from ..services.safety.redact import redact_pii

        out: List[ChatCompletionMessageParam] = []
        for m in messages:
            if isinstance(m, dict) and m.get("role") != "system" and isinstance(m.get("content"), str):
                m = {**m, "content": redact_pii(m["content"]).text}
            out.append(m)
        return out

    def _create(self, model: str, messages: List[ChatCompletionMessageParam], temperature: Optional[float], max_tokens: Optional[int], stream: bool, kwargs: Dict[str, Any]):
        from .reply_language import apply_language_directive

        messages = apply_language_directive(self._redact_messages(messages), kwargs)
        params = self._shape_params(model, temperature, max_tokens, kwargs)
        if stream:
            params["stream"] = True
        try:
            return self.client.chat.completions.create(model=model, messages=messages, **params)
        except Exception as exc:
            if "response_format" in kwargs and "response_format" in str(exc).lower():
                # Older API versions / compatible servers: retry without JSON mode.
                logger.info("Model %s rejected response_format; retrying without it", model)
                kwargs = {k: v for k, v in kwargs.items() if k != "response_format"}
                return self._create(model, messages, temperature, max_tokens, stream, kwargs)
            if model not in self._reasoning_models and self._is_param_rejection(exc):
                logger.info("Model %s rejected sampling params; retrying with reasoning-model params", model)
                self._reasoning_models.add(model)
                params = self._shape_params(model, temperature, max_tokens, kwargs)
                if stream:
                    params["stream"] = True
                return self.client.chat.completions.create(model=model, messages=messages, **params)
            raise

    # -- public API --------------------------------------------------------
    @retry(
        stop=stop_after_attempt(_retry_attempts()),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    def chat_completion(
        self,
        messages: List[ChatCompletionMessageParam],
        temperature: float = 0.7,
        max_tokens: int = 2000,
        deployment: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        model = deployment or self.deployment
        try:
            response = self._create(model, messages, temperature, max_tokens, False, kwargs)
            usage = getattr(response, "usage", None)
            return {
                "choices": [
                    {
                        "message": {"role": choice.message.role, "content": choice.message.content or ""},
                        "finish_reason": choice.finish_reason,
                    }
                    for choice in response.choices
                ],
                "usage": {
                    "prompt_tokens": getattr(usage, "prompt_tokens", 0),
                    "completion_tokens": getattr(usage, "completion_tokens", 0),
                    "total_tokens": getattr(usage, "total_tokens", 0),
                },
                "model": response.model,
            }
        except Exception as exc:
            logger.error("%s chat error: %s", self.provider, exc)
            raise

    def embeddings(self, text: str, engine: Optional[str] = None) -> List[float]:
        model = engine or self.embedding_deployment
        if not model:
            raise RuntimeError("No embedding model configured (set AZURE_OPENAI_EMBEDDING_DEPLOYMENT or OPENAI_EMBEDDING_MODEL)")
        response = self.client.embeddings.create(model=model, input=text)
        return response.data[0].embedding

    @retry(
        stop=stop_after_attempt(_retry_attempts()),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    def chat_completion_stream(
        self,
        messages: List[ChatCompletionMessageParam],
        temperature: float = 0.7,
        max_tokens: int = 2000,
        deployment: Optional[str] = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        model = deployment or self.deployment
        try:
            stream = self._create(model, messages, temperature, max_tokens, True, kwargs)
            for chunk in stream:
                if not chunk.choices:
                    continue
                token = getattr(chunk.choices[0].delta, "content", None)
                if token:
                    yield token
        except Exception as exc:
            logger.error("%s streaming error: %s", self.provider, exc)
            raise


class AzureOpenAIClient(_OpenAICompatClient):
    provider = "azure"

    def __init__(
        self,
        api_key: Optional[str] = None,
        endpoint: Optional[str] = None,
        deployment: Optional[str] = None,
        api_version: Optional[str] = None,
    ):
        super().__init__()
        self.api_key = api_key or settings.AZURE_OPENAI_API_KEY or ""
        self.endpoint = endpoint or settings.AZURE_OPENAI_ENDPOINT or ""
        self.deployment = deployment or settings.AZURE_OPENAI_DEPLOYMENT or "gpt-4"
        self.embedding_deployment = (settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT or "").strip()
        self.api_version = api_version or settings.AZURE_OPENAI_API_VERSION

        if not self.api_key or not self.endpoint:
            raise ValueError("Azure OpenAI credentials not configured")

        self.client = AzureOpenAI(
            api_key=self.api_key,
            api_version=self.api_version,
            azure_endpoint=self.endpoint,
            timeout=float(settings.AI_REQUEST_TIMEOUT_SECONDS),
            max_retries=max(0, int(settings.AI_MAX_RETRIES)),
        )


class OpenAIClient(_OpenAICompatClient):
    """Plain OpenAI, or any OpenAI-compatible server through OPENAI_BASE_URL."""

    provider = "openai"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        super().__init__()
        self.api_key = api_key or settings.OPENAI_API_KEY or ""
        self.deployment = model or settings.OPENAI_MODEL or "gpt-4o-mini"
        self.embedding_deployment = (settings.OPENAI_EMBEDDING_MODEL or "").strip()
        self.base_url = base_url or settings.OPENAI_BASE_URL or None
        if not self.api_key:
            raise ValueError("OpenAI API key not configured")
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=float(settings.AI_REQUEST_TIMEOUT_SECONDS),
            max_retries=max(0, int(settings.AI_MAX_RETRIES)),
        )

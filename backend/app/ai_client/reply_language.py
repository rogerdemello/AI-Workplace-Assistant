"""Per-request "reply in this language" hint for live model calls.

The chat orchestrator sets the language for the duration of one turn; the OpenAI-compatible
client then appends a short directive to the system message of free-text completions.
Structured calls (JSON mode, or system prompts that ask for JSON) are never touched, so
intent/sentiment classifiers keep returning English enums. Mock mode never calls a model.
"""

from __future__ import annotations

import contextvars
from typing import Any, List, Optional

_reply_language: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("reply_language", default=None)
_romanised: contextvars.ContextVar[bool] = contextvars.ContextVar("reply_romanised", default=False)


def set_reply_language(code: Optional[str], *, romanised: bool = False):
    """Set the language for model replies; returns a token for ``reset_reply_language``."""
    t1 = _reply_language.set(code if code and code != "en" else None)
    t2 = _romanised.set(bool(romanised))
    return (t1, t2)


def reset_reply_language(token) -> None:
    try:
        _reply_language.reset(token[0])
        _romanised.reset(token[1])
    except Exception:
        _reply_language.set(None)
        _romanised.set(False)


def get_reply_language() -> Optional[str]:
    return _reply_language.get()


def apply_language_directive(messages: List[Any], kwargs: dict) -> List[Any]:
    """Return ``messages`` with the language directive added to the system prompt (if active)."""
    code = _reply_language.get()
    if not code or "response_format" in kwargs:
        return messages
    sys_idx = next((i for i, m in enumerate(messages) if isinstance(m, dict) and m.get("role") == "system"), None)
    if sys_idx is not None:
        content = messages[sys_idx].get("content")
        if not isinstance(content, str) or "json" in content.lower() or "LANGUAGE: Write your entire reply" in content:
            return messages
    from ..services.chat.language import reply_language_directive

    directive = reply_language_directive(code, romanised=_romanised.get())
    out = list(messages)
    if sys_idx is None:
        out.insert(0, {"role": "system", "content": directive})
    else:
        out[sys_idx] = {**out[sys_idx], "content": f"{out[sys_idx]['content']}\n\n{directive}"}
    return out

"""Compose one human-facing reply from the primary orchestrator plus specialist overlays."""

from __future__ import annotations

import re
from typing import Iterable, List

from ...middleware.security import mask_pii
from ..agents.base import AgentResult


# Overlays below this confidence are dropped so weakly-triggered specialists
# don't pile noise onto the HR voice. Tunable per deployment by editing here.
MIN_OVERLAY_CONFIDENCE = 0.4
# A single overlay should not dominate the reply — clamp prefix/suffix length
# so a misbehaving agent can't spam the user.
MAX_OVERLAY_CHARS = 280


def merge_supplementary(base_reply: str, results: Iterable[AgentResult], *, original_message: str = "") -> str:
    _ = original_message  # reserved for overlap / dedupe heuristics
    prefixes: List[str] = []
    suffixes: List[str] = []
    for r in results:
        if not r.handled:
            continue
        if r.confidence < MIN_OVERLAY_CONFIDENCE:
            continue
        # Mask PII inside overlay text only — the base HR reply legitimately
        # references the user's own email / phone in some flows and shouldn't
        # be redacted. Overlays are specialist-generated and not trusted to
        # know what's safe to surface.
        if r.reply_prefix:
            prefixes.append(mask_pii(r.reply_prefix.strip())[:MAX_OVERLAY_CHARS])
        if r.reply_suffix:
            suffixes.append(mask_pii(r.reply_suffix.strip())[:MAX_OVERLAY_CHARS])

    core = (base_reply or "").strip()
    pre = " ".join(prefixes).strip()
    suf = " ".join(suffixes).strip()

    # The primary reply is the answer and is NEVER trimmed, reordered or dropped.
    # Overlays only wrap it, and an overlay that merely repeats it is skipped.
    if pre and core.lower().startswith(pre.lower()[: min(20, len(pre))]):
        pre = ""
    if suf and suf.lower() in core.lower():
        suf = ""
    parts = [p for p in [pre, core, suf] if p]
    if not parts:
        return ""
    return _collapse_repeated_sentences("\n".join(parts))


def _collapse_repeated_sentences(text: str) -> str:
    """Drop immediately repeated identical sentences; leaves structure/newlines alone."""
    out_lines = []
    for line in text.split("\n"):
        pieces = re.split(r"(?<=[.!?])\s+", line)
        kept = []
        for piece in pieces:
            if kept and piece.strip().lower() == kept[-1].strip().lower():
                continue
            kept.append(piece)
        out_lines.append(" ".join(kept))
    return "\n".join(out_lines).strip()

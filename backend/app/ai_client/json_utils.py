"""Tolerant JSON extraction for model replies (fenced blocks, prose around the object)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional


def parse_json_object(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    """Return the first JSON object in ``raw`` or None. Never raises."""
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except (ValueError, TypeError):
        pass
    start = text.find("{")
    while start >= 0:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start : i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except (ValueError, TypeError):
                        pass
                    break
        start = text.find("{", start + 1)
    return None

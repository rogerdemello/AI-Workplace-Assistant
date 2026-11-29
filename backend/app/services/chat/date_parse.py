"""Model-free date and duration parsing for slot filling (English, India day-first).

Understands ISO dates, ``dd/mm/yyyy``, ``12 Dec`` / ``Dec 12th 2026``, ``today``,
``tomorrow``, ``day after tomorrow`` and weekday names (``next monday``). Results
are ISO strings in order of appearance. This is what lets leave / request flows
complete without a language model.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import List, Optional, Tuple

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAY_RE = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))

_ISO_RE = re.compile(r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?!\d)")
_DMY_RE = re.compile(r"(?<![\d/])(0?[1-9]|[12]\d|3[01])[/.-](0?[1-9]|1[0-2])(?:[/.-](20\d{2}|\d{2}))?(?![\d/])")
_D_MON_RE = re.compile(
    rf"(?<!\d)(0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH_RE})\b(?:[,\s]+(20\d{{2}}))?", re.IGNORECASE
)
_MON_D_RE = re.compile(
    rf"\b({_MONTH_RE})\.?\s+(0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?\b(?:[,\s]+(20\d{{2}}))?", re.IGNORECASE
)
_REL_RE = re.compile(r"\b(day after tomorrow|tomorrow|today|tonight)\b", re.IGNORECASE)
_WEEKDAY_PHRASE_RE = re.compile(rf"\b(?:(next|this|coming|on)\s+)?({_WEEKDAY_RE})\b", re.IGNORECASE)
_DURATION_RE = re.compile(
    r"\b(?:for\s+)?(\d{1,2}|a|an|one|two|three|four|five|six|seven)\s+(?:working\s+)?days?\b(?!\s+ago)", re.IGNORECASE
)
_WORD_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _year_for(month: int, day: int, explicit: Optional[str], today: date) -> Optional[date]:
    if explicit:
        y = int(explicit)
        if y < 100:
            y += 2000
        return _safe_date(y, month, day)
    candidate = _safe_date(today.year, month, day)
    if candidate is None:
        return None
    if candidate < today - timedelta(days=1):
        candidate = _safe_date(today.year + 1, month, day)
    return candidate


def parse_dates(text: str, today: Optional[date] = None) -> List[str]:
    """ISO dates found in ``text``, in order of appearance, de-duplicated."""
    today = today or date.today()
    t = text or ""
    found: List[Tuple[int, date]] = []
    taken: List[Tuple[int, int]] = []

    def free(span: Tuple[int, int]) -> bool:
        return not any(span[0] < b and a < span[1] for a, b in taken)

    def add(m: "re.Match[str]", d: Optional[date]) -> None:
        if d is not None and free(m.span()):
            found.append((m.start(), d))
            taken.append(m.span())

    for m in _ISO_RE.finditer(t):
        add(m, _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _D_MON_RE.finditer(t):
        add(m, _year_for(_MONTHS[m.group(2).lower()], int(m.group(1)), m.group(3), today))
    for m in _MON_D_RE.finditer(t):
        add(m, _year_for(_MONTHS[m.group(1).lower()], int(m.group(2)), m.group(3), today))
    for m in _DMY_RE.finditer(t):
        day, month, year = int(m.group(1)), int(m.group(2)), m.group(3)
        add(m, _year_for(month, day, year, today))
    for m in _REL_RE.finditer(t):
        word = m.group(1).lower()
        offset = {"today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2}[word]
        add(m, today + timedelta(days=offset))
    for m in _WEEKDAY_PHRASE_RE.finditer(t):
        wd = _WEEKDAYS[m.group(2).lower()]
        ahead = (wd - today.weekday()) % 7 or 7
        add(m, today + timedelta(days=ahead))

    found.sort(key=lambda x: x[0])
    out: List[str] = []
    for _, d in found:
        iso = d.isoformat()
        if iso not in out:
            out.append(iso)
    return out


def parse_duration_days(text: str) -> Optional[int]:
    """"for 3 days" / "2 days off" -> 3 / 2. None when no duration is given."""
    m = _DURATION_RE.search(text or "")
    if not m:
        return None
    raw = m.group(1).lower()
    n = _WORD_NUM.get(raw) or (int(raw) if raw.isdigit() else None)
    if n and 1 <= n <= 60:
        return n
    return None


def add_days_iso(iso: str, days: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=max(0, days - 1))).isoformat()

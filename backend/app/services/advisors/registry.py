"""Advisor registry and router for MARK.

Every employee query is routed to one *domain advisor*. The advisor is metadata the
frontend can show ("Policy advisor", persona "advisor") and a handle the orchestrator
uses to pick a handler. Handlers are the existing deterministic engines (leave flow,
RAG, ticket flow, reminders) plus a few honest data handlers; nothing here fabricates
data. The router is deterministic (intent mapping first, then word-boundary keyword
rules), so it works with no model, in mock mode and during outages.

Personas (how the assistant should sound / what role it plays):
  assistant - transactional: gets a task done (leave, tickets, reminders, IT)
  advisor   - guidance: explains policy, pay, career options; cites sources, never guesses
  friend    - supportive: wellbeing, appreciation, small talk
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Optional, Pattern, Tuple


@dataclass(frozen=True)
class Advisor:
    key: str
    label: str
    persona: str  # assistant | advisor | friend
    description: str
    #: Intents that map straight to this advisor.
    intents: Tuple[str, ...] = ()
    #: Word-boundary keyword rule used when the intent is generic.
    keywords: Optional[Pattern[str]] = field(default=None, compare=False)
    #: Extra instruction appended to the model prompt for free-chat answers.
    prompt_hint: str = ""


def _rx(pattern: str) -> Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


ADVISORS: Dict[str, Advisor] = {
    "wellbeing": Advisor(
        key="wellbeing", label="Wellbeing buddy", persona="friend",
        description="Emotional support, burnout, stress, resignation conversations, crisis support and appreciation.",
        intents=("crisis_support", "emotional", "resignation_support", "appreciation"),
        keywords=_rx(r"\b(stress(?:ed)?|anxious|anxiety|burn(?:ed|t)?\s?out|overwhelm(?:ed|ing)|lonely|depress(?:ed|ion)|panic|sad|mental health|exhausted|can'?t cope)\b"),
        prompt_hint="Be warm and unhurried. Do not joke about distress. Never give medical advice; point to the EAP and HR for support.",
    ),
    "policy": Advisor(
        key="policy", label="Policy advisor", persona="advisor",
        description="Company policy and benefits answers grounded in the uploaded policy documents, with citations.",
        intents=("policy_query", "benefits_question"),
        keywords=_rx(r"\b(policy|policies|handbook|benefits?|insurance|entitle(?:d|ment)|notice period|probation|dress code|code of conduct)\b"),
        prompt_hint="Answer only from provided policy text; if it is not there, say so and offer HR.",
    ),
    "leave": Advisor(
        key="leave", label="Leave assistant", persona="assistant",
        description="Apply for leave, check leave balance, cancel or review leave requests.",
        intents=("leave_request", "leave_balance"),
        keywords=_rx(r"\b(leave|time off|day off|days off|vacation|sick day|pto|wfh|work from home)\b"),
    ),
    "attendance": Advisor(
        key="attendance", label="Attendance data assist", persona="assistant",
        description="Attendance, holidays and working-time questions answered from real records, or an honest 'not available'.",
        intents=(),
        keywords=_rx(r"\b(attendance|clock(?:ed)?[ -](?:in|out)|present days|absent|late marks?|holidays?|shift roster|working days|days? (?:did )?i (?:work|worked|attend|attended)|hours? (?:did )?i work(?:ed)?|days? (?:have )?i (?:been )?(?:worked|present))\b"),
    ),
    "payroll": Advisor(
        key="payroll", label="Payroll & documents advisor", persona="advisor",
        description="Payslips, salary letters, tax forms, reimbursements and pay questions.",
        intents=("document_request", "expense_claim"),
        keywords=_rx(r"\b(salary|payslips?|pay slips?|ctc|increment|appraisal|bonus|tax|form 16|tds|pf|provident fund|reimburse(?:ment)?|payroll|payday|deduction)\b"),
        prompt_hint="Never state any individual's salary or figures you were not given.",
    ),
    "career": Advisor(
        key="career", label="Career advisor", persona="advisor",
        description="Career growth, skills gaps against role levels, suggested courses, internal mobility and learning guidance.",
        intents=(),
        keywords=_rx(r"\b(career|promotion|promoted|growth path|tech lead|skills?|upskill|learn(?:ing)?|courses?|training|certification|mentor(?:ship)?|internal (?:job|transfer|opening))\b"),
        prompt_hint="Give general career guidance. Do NOT invent internal programmes, courses, roles or policies; say when you do not have the company catalogue.",
    ),
    "it_helpdesk": Advisor(
        key="it_helpdesk", label="IT helpdesk", persona="assistant",
        description="Laptop, VPN, access, software and equipment problems; raises an IT ticket.",
        intents=(),
        keywords=_rx(r"\b(laptop|vpn|wi-?fi|password reset|reset my password|locked out|printer|software|install|monitor|keyboard|mouse|email (?:is )?not working|can'?t (?:log ?in|connect|access)|won'?t (?:connect|start|boot|open)|system access|access request|outlook|teams not)\b"),
    ),
    "general": Advisor(
        key="general", label="MARK", persona="friend",
        description="Everything else: tickets, reminders, scheduling help, small talk.",
        intents=("ticket_create", "complaint", "escalate_ticket", "reminder", "help_request", "email_draft",
                 "appointment_request", "shift_change_request", "greeting", "general_query"),
    ),
}

#: Evaluation order for keyword rules (most specific domain first).
_KEYWORD_ORDER = ("wellbeing", "it_helpdesk", "attendance", "payroll", "leave", "policy", "career")

PERSONAS = {
    "assistant": "Gets tasks done quickly and confirms what it did.",
    "advisor": "Explains and recommends; cites sources and never guesses.",
    "friend": "Warm and human; listens first.",
}


@dataclass(frozen=True)
class AdvisorDecision:
    advisor: str
    label: str
    persona: str
    confidence: float
    reason: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "key": self.advisor,
            "label": self.label,
            "persona": self.persona,
            "confidence": self.confidence,
            "reason": self.reason,
        }


def route_advisor(message: str, intent: Optional[str] = None, active_flow: Optional[str] = None) -> AdvisorDecision:
    """Pick the domain advisor for one turn."""
    text = message or ""

    if active_flow:
        flow_map = {
            "leave_request": "leave", "ticket": "general", "policy_query": "policy",
            "document_request": "payroll", "expense_claim": "payroll",
            "appointment_request": "general", "shift_change_request": "general",
        }
        key = flow_map.get(active_flow, "general")
        a = ADVISORS[key]
        return AdvisorDecision(a.key, a.label, a.persona, 0.95, f"active flow: {active_flow}")

    # 1) Safety and explicit intents win.
    if intent == "crisis_support":
        a = ADVISORS["wellbeing"]
        return AdvisorDecision(a.key, a.label, a.persona, 1.0, "safety gate")
    if intent and intent not in ("general_query", "help_request", "greeting"):
        for a in ADVISORS.values():
            if intent in a.intents and a.key != "general":
                return AdvisorDecision(a.key, a.label, a.persona, 0.9, f"intent: {intent}")

    # 2) Keyword rules for generic intents.
    for key in _KEYWORD_ORDER:
        a = ADVISORS[key]
        if a.keywords and a.keywords.search(text):
            return AdvisorDecision(a.key, a.label, a.persona, 0.75, f"keywords: {key}")

    # 3) Intent fallback to the general advisor.
    a = ADVISORS["general"]
    if intent == "greeting":
        return AdvisorDecision(a.key, a.label, "friend", 0.8, "intent: greeting")
    return AdvisorDecision(a.key, a.label, a.persona, 0.5, "default")


def advisor_catalog() -> list:
    """Registry as plain data (for an HR/engineering 'what can Mark do' view)."""
    return [
        {"key": a.key, "label": a.label, "persona": a.persona, "description": a.description}
        for a in ADVISORS.values()
    ]


_MONTH_ABBR = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
_DATA_LOOKUP = re.compile(
    r"\b(?:"
    r"(?:show|view|see|check|display)\s+(?:me\s+)?(?:my\s+|the\s+)?(?:(?:last|latest|recent|previous)\s+)?(?:payslips?|pay\s+slips?|salary\s+slips?)"
    r"|(?:last|latest|recent|previous)\s+(?:payslips?|pay\s+slips?|salary\s+slips?)"
    rf"|(?:payslips?|pay\s+slips?)\s+(?:for|of)\s+{_MONTH_ABBR}[a-z]*"
    r"|what\s+(?:is|was)\s+my\s+(?:net\s+pay|take[- ]?home)"
    r"|how\s+many\s+days\s+(?:did|have)\s+i\s+(?:work|worked|attend|attended)"
    r"|days?\s+(?:did\s+)?i\s+(?:work|worked)|hours?\s+(?:did\s+)?i\s+(?:work|worked)"
    r"|(?:next|upcoming)\s+(?:public\s+|company\s+)?holiday"
    r")\b",
    re.IGNORECASE,
)


def is_data_lookup(message: str) -> bool:
    """True for read-only Data Assist questions (payslip summary, days worked, next holiday).

    Used by the chat layer so these are answered from real rows instead of starting the
    document-request flow or the policy handler. Requests ("I need my payslip") do not match.
    """
    return bool(_DATA_LOOKUP.search(message or ""))

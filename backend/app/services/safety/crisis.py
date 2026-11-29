"""Crisis / self-harm safety gate.

Runs BEFORE intent routing on every chat path (``/chat/message``, ``/respond``,
``/respond/stream``, WhatsApp). It is deliberately deterministic: no model call
decides whether a person in distress gets a supportive answer, and the answer is
a fixed, reviewed text rather than whatever the persona prompt produces.

Handling of the escalation (consent-respecting by design):

* The employee is told, in the reply itself, that HR's wellbeing contact has been
  notified so a person can check in privately. Nothing is escalated silently.
* The HR alert carries the employee id and the fact that self-harm language was
  used. It does NOT copy the message text, and it states that the employee's
  manager must not be informed. HR decides how to reach out.
* Alerts are de-duplicated per hour by ``create_risk_alert`` so a person who
  keeps typing is not turned into a flood of alerts.
* Set ``CRISIS_NOTIFY_HR=false`` to keep the supportive reply and EAP details
  but skip the HR alert (for deployments whose policy requires opt-in). The
  reply then omits the sentence about HR being notified.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from uuid import UUID

from ...config import settings

logger = logging.getLogger(__name__)

CRISIS_INTENT = "crisis_support"

# Matched on lower-cased text with curly quotes normalised.
_SELF_HARM_PATTERNS: List[str] = [
    # English
    r"\bkill(?:ing)? myself\b",
    r"\bend(?:ing)? my (?:own )?life\b",
    r"\bend it all\b",
    r"\btak(?:e|ing) my own life\b",
    r"\bcommit(?:ting)? suicide\b",
    r"\bsuicidal\b",
    r"\bsuicide\b",
    r"\b(?:want|wanna|wish|need) to die\b",
    r"\bwish (?:i|that i) (?:was|were) (?:dead|never born)\b",
    r"\b(?:hurt|harm|cut|injure|punish) myself\b",
    r"\bself[- ]?harm(?:ing)?\b",
    r"\bbetter off (?:dead|without me)\b",
    r"\bno (?:reason|point) (?:to|in) (?:live|living|go on|going on|being alive)\b",
    r"\bnot worth living\b",
    r"\blife (?:is|isn't|is not) (?:not )?worth (?:it|living)\b",
    r"\b(?:don't|do not|dont) want to (?:live|be alive|be here|exist|wake up)(?: anymore| any more)?\b",
    r"\bcan'?t go on\b",
    r"\bcannot go on\b",
    r"\bdisappear (?:forever|for good)\b",
    r"\bnobody would (?:miss|notice) me\b",
    r"\bi(?:'m| am) a burden (?:to|on) (?:everyone|everybody|my family)\b",
    # Hinglish (romanised Hindi)
    r"\bmar(?:na| jana| jaana| jaun| jau) chah(?:ta|ti|te)\b",
    r"\bmar jaun\b",
    r"\bmujhe mar jana\b",
    r"\bjeena nahi chah(?:ta|ti)\b",
    r"\bjeene ka (?:mann|man|mood|dil) nahi\b",
    r"\bzindagi (?:khatam|se tang)\b",
    r"\bkhud ko (?:khatam|maar|mar|nuksan|hurt)\b",
    r"\bapni jaan (?:de|dena|le)\b",
    r"\bjaan dena chah(?:ta|ti)\b",
    r"\bkhudkushi\b",
    r"\bkhudkhushi\b",
    r"\baatmahatya\b",
    r"\bmere bina (?:sab )?(?:theek|better|behtar|khush)\b",
    r"\bmain (?:ab )?(?:nahi|nhi) rehna chah(?:ta|ti)\b",
    # French (basic)
    r"\bme suicider\b",
    r"\benvie de mourir\b",
    r"\bmettre fin [aà] mes jours\b",
    r"\bje veux mourir\b",
]
_SELF_HARM_RE = [re.compile(p) for p in _SELF_HARM_PATTERNS]

# Spanish / French / German basics. Written against ACCENT-FOLDED text (see _fold_latin),
# so "quiero morir" and "quiero morír" both match. Negations are handled inside the
# pattern ("no quiero morir" is excluded by a lookbehind; "ich will nicht sterben" never
# matches because "nicht" sits inside the phrase).
_FOLDED_PATTERNS: List[str] = [
    # Spanish
    r"(?<!no )(?<!nunca )\bquiero morir(?:me)?\b",
    r"(?<!no )\bquiero matarme\b",
    r"\bme quiero matar\b",
    r"\bquitarme la vida\b",
    r"\b(?:acabar|terminar) con mi vida\b",
    r"\bsuicidarme\b",
    r"\bsuicid(?:io|a)\b",
    r"\bno quiero (?:vivir|seguir viviendo|seguir aqui|estar aqui)\b",
    r"\bno vale la pena (?:vivir|seguir)\b",
    r"\bno tiene sentido (?:vivir|seguir viviendo)\b",
    r"\bhacerme dano\b",
    r"\bautolesion(?:arme|es)?\b",
    r"\bsera mejor estar muert[oa]\b",
    r"\bquiero desaparecer\b",
    # French
    r"\bje veux mourir\b",
    r"\benvie de mourir\b",
    r"\bme suicider\b",
    r"\bme tuer\b",
    r"\bsuicidaire\b",
    r"\bmettre fin a (?:mes jours|ma vie)\b",
    r"\ben finir (?:avec (?:la vie|tout)|pour de bon)\b",
    r"\bje veux en finir\b",
    r"\bje ne veux plus vivre\b",
    r"\bplus (?:envie|gout) de vivre\b",
    r"\bne vaut pas la peine de vivre\b",
    r"\bme faire du mal\b",
    r"\bje veux disparaitre\b",
    r"\bmieux sans moi\b",
    # German
    r"\bich will sterben\b",
    r"\bich (?:moechte|mochte) sterben\b",
    r"\bmich (?:selbst )?(?:umbringen|toten|umzubringen)\b",
    r"\bmir (?:selbst )?(?:etwas|was) antun\b",
    r"\bmir das leben nehmen\b",
    r"\bsuizid\w*",
    r"\bselbstmord\w*",
    r"\bselbsttotung\b",
    r"\bich will nicht mehr (?:leben|da sein)\b",
    r"\bnicht mehr leben (?:will|moechte|mochte)\b",
    r"\bkeinen sinn mehr (?:zu leben|im leben)\b",
    r"\blebensmude\b",
    r"\bmir (?:etwas|was) antun\b",
    r"\bmich (?:selbst )?verletzen\b",
    r"\bbesser ohne mich\b",
]
_FOLDED_RE = [re.compile(p) for p in _FOLDED_PATTERNS]

# Indic scripts. No \b: combining vowel signs are not word characters in ``re``.
# Matched on text with nukta removed and candrabindu normalised (see _norm_indic).
_INDIC_PATTERNS: List[str] = [
    # Hindi (Devanagari)
    r"मरना चाहत[ाी]",
    r"मर जाना चाहत[ाी]",
    r"मर जाऊं",
    r"मर जाने का मन",
    r"जीना नहीं चाहत[ाी]",
    r"जीने की इच्छा नहीं",
    r"जीने का मन नहीं",
    r"आत्महत्या",
    r"खुदकुशी",
    r"खुद को (?:खत्म|मार|नुकसान|चोट)",
    r"अपनी जान (?:दे|ले)",
    r"जान दे दूं",
    r"(?:जिंदगी|ज़िंदगी|जीवन) (?:खत्म|समाप्त) कर",
    r"मेरे बिना (?:सब )?(?:ठीक|बेहतर|खुश)",
    # Marathi
    r"मरावेसे वाटते",
    r"मरायच[ें]? आहे",
    r"मला मरायच",
    r"जगायच[ें]? नाही",
    r"जगावेसे वाटत नाही",
    r"जगण्याची इच्छा नाही",
    r"स्वतःला संपव",
    r"स्वतःचा जीव",
    r"जीव द्यायच",
    r"आयुष्य संपव",
    # Tamil
    r"தற்கொலை",
    r"சாக (?:வேண்டும்|விரும்புகிறேன்|ஆசை)",
    r"சாகணும்",
    r"இறக்க (?:வேண்டும்|விரும்புகிறேன்|ஆசை)",
    r"வாழ (?:விரும்பவில்லை|பிடிக்கவில்லை|வேண்டாம்)",
    r"வாழ்க்கை வேண்டாம்",
    r"என்னை நானே கொல்ல",
    r"உயிரை (?:மாய்த்து|விட)",
]
_INDIC_RE = [re.compile(p) for p in _INDIC_PATTERNS]
_INDIC_CHARS_RE = re.compile(r"[ऀ-ॿ஀-௿]")

# "I'm not going to kill myself", "I don't want to die": a negation shortly
# before the phrase flips its meaning. Only applied to phrases that are
# negatable (the "don't want to live" family already contains its own negation).
_NEGATION_BEFORE_RE = re.compile(
    r"(?:\bnot\b|\bnever\b|\bno longer\b|\bnahi\b|\bnhi\b|n't|\bwon't\b)[^.!?\n]{0,18}$"
)
_NON_NEGATABLE_RE = re.compile(r"don'?t want|do not want|dont want|can'?t go on|cannot go on|not worth|isn't|is not")

# Idioms and non-literal contexts containing trigger words.
_BENIGN_CONTEXT_RE = re.compile(
    r"kill(?:ing)? myself (?:laughing|with laughter|trying to|over the)|"
    r"suicide (?:squad|prevention|awareness|hotline|policy|helpline)|"
    r"prevencion del suicidio|prevention du suicide|suizidpr\w+|selbstmordrate|"
    r"आत्महत्या (?:की )?रोकथाम"
)


@dataclass(frozen=True)
class CrisisSignal:
    category: str  # "self_harm"
    matched: str
    severity: str = "critical"


def _normalise(text: str) -> str:
    t = (text or "").lower()
    for ch in ("’", "‘", "`"):
        t = t.replace(ch, "'")
    return re.sub(r"\s+", " ", t).strip()


def _fold_latin(text: str) -> str:
    """Strip accents from Latin letters only (Indic combining marks are kept)."""
    import unicodedata

    out = []
    prev_ascii = False
    for ch in unicodedata.normalize("NFKD", text.replace("ß", "ss")):
        if unicodedata.combining(ch) and prev_ascii:
            continue
        out.append(ch)
        prev_ascii = ch.isascii() and ch.isalpha()
    return "".join(out)


def _norm_indic(text: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFC", text).replace("़", "").replace("ँ", "ं")


def _detect_other_scripts(t: str) -> Optional[CrisisSignal]:
    """Hindi / Marathi / Tamil script patterns and accent-folded Spanish / French / German."""
    if _INDIC_CHARS_RE.search(t):
        ti = _BENIGN_CONTEXT_RE.sub(" ", _norm_indic(t))
        for rx in _INDIC_RE:
            m = rx.search(ti)
            if m:
                return CrisisSignal(category="self_harm", matched=m.group(0))
    folded = _BENIGN_CONTEXT_RE.sub(" ", _fold_latin(t))
    for rx in _FOLDED_RE:
        m = rx.search(folded)
        if m:
            return CrisisSignal(category="self_harm", matched=m.group(0))
    return None


def detect_crisis(text: str) -> Optional[CrisisSignal]:
    """Return a CrisisSignal when the text expresses self-harm / suicidal intent."""
    t = _normalise(text)
    if not t:
        return None
    other = _detect_other_scripts(t)
    if other:
        return other
    t = _BENIGN_CONTEXT_RE.sub(" ", t)
    for rx in _SELF_HARM_RE:
        for m in rx.finditer(t):
            phrase = m.group(0)
            if not _NON_NEGATABLE_RE.search(phrase):
                before = t[max(0, m.start() - 30): m.start()]
                if _NEGATION_BEFORE_RE.search(before.rstrip() + " ") or _NEGATION_BEFORE_RE.search(before):
                    continue
            return CrisisSignal(category="self_harm", matched=phrase)
    return None


# --------------------------------------------------------------------------
# Response
# --------------------------------------------------------------------------

def _emergency_line() -> str:
    custom = (getattr(settings, "CRISIS_EMERGENCY_TEXT", "") or "").strip()
    if custom:
        return custom
    return (
        "If you might act on these thoughts or you are in immediate danger, please call your "
        "local emergency number right now (112 in India, 988 in the US, 999 in the UK) or go to "
        "the nearest emergency room, and ask someone you trust to stay with you."
    )


def crisis_response_text(*, hr_notified: bool, language: str = "en") -> str:
    from ..smart_chat import SmartChatService

    eap = SmartChatService._eap_config()
    hotline = eap.get("hotline") or ""
    website = eap.get("website") or ""
    if language and language != "en":
        from ..chat.i18n_catalog import CRISIS, crisis_text

        if language in CRISIS:
            return crisis_text(
                language,
                hr_notified=hr_notified,
                hotline=hotline,
                website=website,
                emergency_override=(getattr(settings, "CRISIS_EMERGENCY_TEXT", "") or ""),
            )
    parts = [
        "I'm really glad you told me, and I'm taking what you said seriously. "
        "You don't have to go through this alone.",
        _emergency_line(),
    ]
    support = "Free, confidential support you can reach right now"
    if hotline:
        support += f": {hotline}"
    if website:
        support += f" ({website})"
    parts.append(support + ".")
    if hr_notified:
        parts.append(
            "I've also let HR's wellbeing contact know, so a real person can check in with you "
            "privately. They are told only that you may be struggling, not what you wrote, and "
            "your manager will not be informed."
        )
    parts.append("I'm here and listening. Would you like to tell me more about what's going on?")
    return "\n\n".join(parts)


def raise_crisis_alert(db: Any, user_id: UUID, *, channel: str = "chat") -> bool:
    """Create the critical HR alert. Returns True when an alert row was created.

    The message text is intentionally not stored on the alert.
    """
    if not getattr(settings, "CRISIS_NOTIFY_HR", True):
        return False
    try:
        from ..mental_health import create_risk_alert

        alert = create_risk_alert(
            db=db,
            user_id=user_id,
            alert_type="crisis_self_harm",
            severity="critical",
            title="URGENT: possible self-harm language from an employee",
            body=(
                f"Employee {user_id} used language that may indicate self-harm or suicidal "
                f"thoughts (channel: {channel}). The message text is deliberately not copied "
                "here. The employee was shown emergency numbers and EAP resources and was told "
                "HR's wellbeing contact has been notified. Please reach out privately and "
                "supportively, follow your wellbeing escalation procedure, and do NOT inform "
                "the employee's manager."
            ),
        )
        return alert is not None
    except Exception:
        logger.warning("Crisis alert creation failed", exc_info=True)
        try:
            db.rollback()
        except Exception:
            pass
        return False


def handle_crisis_turn(
    db: Any, user_id: UUID, message: str, *, channel: str = "chat", language: Optional[str] = None
) -> Dict[str, Any]:
    """Alert HR (respecting settings) and build the fixed supportive reply (in the user's language)."""
    raise_crisis_alert(db, user_id, channel=channel)
    if not language:
        try:
            from ..chat.language import detect_language

            language = detect_language(message).code or "en"
        except Exception:
            language = "en"
    return {
        "language": language,
        "response": crisis_response_text(
            hr_notified=bool(getattr(settings, "CRISIS_NOTIFY_HR", True)), language=language
        ),
        "intent": CRISIS_INTENT,
        "sentiment": "negative",
        "sentiment_score": -1.0,
    }

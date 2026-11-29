"""Language detection, user preference and English normalisation for employee chat.

Supported reply languages: English, Hindi (Devanagari and romanised "Hinglish"),
Spanish, French, German, Marathi and Tamil.

Three separate concerns live here:

* ``detect_language`` - script ranges (Devanagari / Tamil) plus stop-word scoring for
  Latin-script text. Cheap, deterministic, no model call. Returns ``None`` for text too
  short or generic to tell ("ok", "2026-05-01"); callers then keep the conversation's
  previous language.
* user preference - stored in ``user_profiles.preferences["language"]`` ("auto" or
  absent means "follow what the user writes").
* ``normalise_to_english`` - maps common HR phrases in the other languages onto the
  English trigger phrases the keyword-based intent code understands ("quiero solicitar
  vacaciones" -> "apply leave"). Only the *intent* text is normalised; flow slots keep
  the employee's own words.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

logger = logging.getLogger(__name__)

DEFAULT_LANGUAGE = "en"
AUTO = "auto"

#: code -> (English name, native name)
SUPPORTED_LANGUAGES: Dict[str, Tuple[str, str]] = {
    "en": ("English", "English"),
    "hi": ("Hindi", "हिन्दी"),
    "es": ("Spanish", "Español"),
    "fr": ("French", "Français"),
    "de": ("German", "Deutsch"),
    "mr": ("Marathi", "मराठी"),
    "ta": ("Tamil", "தமிழ்"),
}

PREFERENCE_KEY = "language"


def is_supported(code: Optional[str]) -> bool:
    return bool(code) and str(code).lower() in SUPPORTED_LANGUAGES


def language_name(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES[DEFAULT_LANGUAGE])[0]


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------

_DEVANAGARI_RE = re.compile(r"[ऀ-ॿ]")
_TAMIL_RE = re.compile(r"[஀-௿]")
_LATIN_WORD_RE = re.compile(r"[a-zA-ZÀ-ſ]+(?:['’][a-zA-Z]+)?")

_MARATHI_MARKERS = {
    "आहे", "आहेत", "मला", "माझ्या", "माझा", "माझी", "माझे", "आणि", "काय", "नाही", "पाहिजे", "हवी", "हवे",
    "हवा", "करायचे", "करायचं", "करायची", "तुम्ही", "तुमचे", "तुमची", "आम्ही", "कसे", "किती", "कुठे", "होते",
    "मी", "रजा", "सुट्टी", "सुट्ट्या", "तक्रार", "राजीनामा", "घ्यायची", "घ्यायचे", "वाटते", "वाटत", "नको", "होय",
    "लागेल", "द्या", "कृपया", "आता", "आज", "उद्या", "का", "ते", "तो", "ती",
}
_HINDI_MARKERS = {
    "है", "हैं", "मुझे", "मैं", "और", "क्या", "हूँ", "हूं", "के", "में", "को", "नहीं", "चाहिए", "चाहिये", "छुट्टी",
    "कर", "रहा", "रही", "रहे", "मेरा", "मेरी", "मेरे", "आप", "हम", "कैसे", "कितनी", "कितने", "से", "पर", "का", "की",
    "कृपया", "बहुत", "था", "थी", "तो", "लेकिन", "क्यों", "कब", "कहाँ", "जी", "हाँ", "हां", "ठीक", "अभी", "आज",
    "कल", "चाहता", "चाहती", "सकता", "सकती", "लेनी", "लेना", "करना", "करनी", "इस्तीफा", "शिकायत", "वेतन",
}

# Stop-word / marker lists for Latin-script languages (accent-folded, lower case).
_STOPWORDS: Dict[str, Dict[str, int]] = {
    "en": {w: 1 for w in (
        "the", "and", "is", "are", "to", "of", "i", "my", "you", "how", "what", "can", "do", "want", "need",
        "please", "have", "for", "with", "this", "that", "about", "not", "would", "like", "leave", "hello",
        "hi", "thanks", "thank", "am", "was", "it", "in", "on", "me", "we", "if", "when", "which", "could",
        "should", "much", "many", "get", "from", "at", "be", "has", "had", "so", "but", "just", "help",
    )},
    "es": {
        **{w: 1 for w in (
            "el", "los", "las", "de", "que", "y", "en", "un", "una", "por", "con", "mi", "mis", "es", "esta",
            "estoy", "tengo", "como", "cuantos", "cuantas", "para", "al", "del", "se", "lo", "su", "pero",
            "mas", "muy", "porque", "cuando", "donde", "puedo", "puede",
        )},
        **{w: 2 for w in (
            "quiero", "necesito", "hola", "gracias", "vacaciones", "dias", "solicitar", "politica", "ayuda",
            "favor", "buenos", "buenas", "tardes", "noches", "quisiera", "queja", "cuanto", "tengo", "nomina",
            "sueldo", "trabajo", "jefe", "pedir", "licencia", "permiso", "si", "claro", "vale", "hoy", "manana",
        )},
    },
    "fr": {
        **{w: 1 for w in (
            "le", "les", "des", "du", "de", "et", "est", "je", "suis", "mon", "ma", "mes", "pour", "avec", "que",
            "qui", "pas", "ne", "vous", "nous", "un", "une", "au", "aux", "dans", "sur", "ce", "cette", "mais",
            "ou", "il", "elle", "j", "d", "l", "c'est", "j'ai", "je'ai",
        )},
        **{w: 2 for w in (
            "bonjour", "merci", "voudrais", "veux", "conge", "conges", "jours", "combien", "comment", "besoin",
            "plait", "salut", "oui", "non", "peux", "puis", "demande", "avoir", "patron", "chef", "travail",
            "aujourd", "demain", "bonsoir", "ai", "j'ai", "s'il", "m'a", "n'ai", "suis",
            "je", "vous", "mourir", "veux", "suicider",
        )},
    },
    "de": {
        **{w: 1 for w in (
            "der", "die", "das", "und", "ist", "ich", "mein", "meine", "mir", "mich", "nicht", "kein", "keine",
            "ein", "eine", "wie", "was", "fur", "mit", "zu", "auf", "von", "den", "dem", "im", "es", "bin", "habe",
            "haben", "kann", "auch", "aber", "oder", "wenn", "wann", "wo", "sind", "wird",
        )},
        **{w: 2 for w in (
            "mochte", "moechte", "brauche", "urlaub", "hallo", "danke", "bitte", "tage", "wieviel", "viele",
            "gerne", "nein", "ja", "chef", "arbeit", "gehalt", "krank", "heute", "morgen", "beschwerde",
            "guten", "tag", "urlaubstage", "vorgesetzter", "vorgesetzten",
            "ich", "mich", "mir", "nicht", "sterben", "umbringen", "leben", "will",
        )},
    },
    "hi-latn": {
        **{w: 1 for w in (
            "ka", "ki", "ke", "ko", "se", "par", "ho", "tha", "thi", "toh", "aur", "me", "mein", "main", "hum",
            "kar", "raha", "rahi", "rahe", "to", "bhi", "ye", "yeh", "woh", "wo", "hai", "hain", "hu", "hoon",
        )},
        **{w: 2 for w in (
            "mujhe", "mera", "meri", "mere", "nahi", "nahin", "nhi", "kya", "kaise", "kaun", "kab", "kitni",
            "kitne", "chahiye", "chahta", "chahti", "karna", "karni", "karo", "aap", "aapka", "aapki", "bahut",
            "chhutti", "chutti", "abhi", "kal", "aaj", "lena", "dena", "paisa", "namaste", "shukriya",
            "dhanyavad", "kripya", "bataiye", "batao", "lekin", "kyun", "kyu", "pareshan", "zaroorat", "haan",
            "han", "ji", "theek", "thik", "accha", "achha", "bhai", "yaar", "chahie", "lagta", "lag", "gaya",
            "gayi", "diya", "kijiye", "kijiyega", "dijiye", "mat", "wala", "wali", "bilkul", "sahi", "bol",
            "rahi", "sakta", "sakti", "padega", "milega", "mil", "kuch", "koi", "sab", "tum", "tumhara",
        )},
    },
}

_STRONG_CHAR_HINTS: List[Tuple[str, str, int]] = [
    (r"[ñ¿¡]", "es", 3),
    (r"ß", "de", 3),
    (r"[äöü]", "de", 1),
    (r"[çœêèùûîôàâ]", "fr", 1),
]


def fold_latin(text: str) -> str:
    """Lower-case and strip accents from Latin letters, leaving Indic scripts intact."""
    out: List[str] = []
    prev_ascii = False
    for ch in unicodedata.normalize("NFKD", (text or "").lower().replace("ß", "ss")):
        if unicodedata.combining(ch) and prev_ascii:
            continue
        out.append(ch)
        prev_ascii = ch.isascii() and ch.isalpha()
    return "".join(out).replace("’", "'")


@dataclass(frozen=True)
class Detection:
    code: Optional[str]  # None when the text is too short / generic to tell
    confidence: float = 0.0
    script: str = "latin"  # "latin" | "devanagari" | "tamil"
    #: True when Hindi was written in Latin script ("Hinglish").
    romanised: bool = False
    reason: str = ""


def _tokens(text: str) -> List[str]:
    return [t.lower() for t in _LATIN_WORD_RE.findall(text or "")]


def detect_language(text: str) -> Detection:
    """Best-effort language of one message. ``code`` is None when it cannot be told."""
    raw = (text or "").strip()
    if not raw:
        return Detection(None)

    tamil = len(_TAMIL_RE.findall(raw))
    deva = len(_DEVANAGARI_RE.findall(raw))
    latin = len(re.findall(r"[A-Za-zÀ-ſ]", raw))
    total = tamil + deva + latin
    if total == 0:
        return Detection(None)

    if tamil and tamil >= max(deva, latin * 0.5):
        return Detection("ta", 0.98, "tamil", reason="script")

    if deva and deva >= latin * 0.5:
        words = set(re.findall(r"[ऀ-ॿ]+", raw))
        mr = len(words & _MARATHI_MARKERS)
        # Markers shared with Hindi ("का", "नहीं") are not in the Marathi set on purpose.
        hi = len(words & (_HINDI_MARKERS - _MARATHI_MARKERS))
        if mr > hi:
            return Detection("mr", min(0.95, 0.6 + 0.1 * mr), "devanagari", reason="marathi markers")
        return Detection("hi", 0.9 if (hi or not mr) else 0.6, "devanagari", reason="script")

    folded = fold_latin(raw)
    tokens = [t.strip("'") for t in re.findall(r"[a-z]+(?:'[a-z]+)?", folded)]
    scores: Dict[str, float] = {k: 0.0 for k in _STOPWORDS}
    for tok in tokens:
        for lang, words in _STOPWORDS.items():
            w = words.get(tok)
            if w is None and "'" in tok:
                w = words.get(tok.split("'")[0])
            if w:
                scores[lang] += w
    for pattern, lang, weight in _STRONG_CHAR_HINTS:
        if re.search(pattern, raw.lower()):
            scores[lang] += weight

    best = max(scores, key=lambda k: scores[k])
    best_score = scores[best]
    others = sorted((v for k, v in scores.items() if k != best), reverse=True)
    runner_up = others[0] if others else 0.0
    n = max(1, len(tokens))

    # English wins ties: its stop-words are the most common in mixed text.
    if scores["en"] >= best_score and scores["en"] > 0:
        best, best_score = "en", scores["en"]
        runner_up = max(v for k, v in scores.items() if k != "en")

    min_score = 1.5 if n <= 3 else 2.0
    if best_score < min_score or best_score <= runner_up:
        return Detection(None, reason="ambiguous")
    conf = min(0.95, 0.4 + 0.5 * (best_score - runner_up) / max(best_score, 1.0) + 0.05 * min(n, 6))
    if best == "hi-latn":
        return Detection("hi", conf, "latin", romanised=True, reason="hinglish stopwords")
    return Detection(best, conf, "latin", reason="stopwords")


# --------------------------------------------------------------------------
# Resolution (explicit preference > detection > sticky previous language)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class LanguageDecision:
    #: language of the incoming message (drives normalisation)
    message_language: str
    #: language the reply must be written in
    reply_language: str
    source: str  # preference | detected | sticky | default
    romanised: bool = False
    detected: Optional[str] = None


def resolve_language(
    message: str,
    *,
    preference: Optional[str] = None,
    previous: Optional[str] = None,
    previous_romanised: bool = False,
) -> LanguageDecision:
    det = detect_language(message)
    pref = (preference or "").strip().lower()
    if pref and pref != AUTO and pref not in SUPPORTED_LANGUAGES:
        pref = ""

    if det.code:
        msg_lang, romanised = det.code, det.romanised
        src = "detected"
    elif previous and previous in SUPPORTED_LANGUAGES:
        msg_lang, romanised, src = previous, previous_romanised, "sticky"
    else:
        msg_lang, romanised, src = DEFAULT_LANGUAGE, False, "default"

    if pref and pref != AUTO:
        return LanguageDecision(msg_lang, pref, "preference", romanised and pref == "hi", det.code)
    return LanguageDecision(msg_lang, msg_lang, src, romanised, det.code)


# --------------------------------------------------------------------------
# User preference storage (user_profiles.preferences["language"])
# --------------------------------------------------------------------------

def get_language_preference(db: Any, user_id: UUID) -> str:
    """Stored preference: a supported code, or ``"auto"`` when unset."""
    try:
        from ...models.user_profile import UserProfile

        row = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
        prefs = (row.preferences or {}) if row is not None else {}
        value = str(prefs.get(PREFERENCE_KEY) or "").strip().lower()
        return value if value in SUPPORTED_LANGUAGES else AUTO
    except Exception:
        logger.warning("Could not read language preference", exc_info=True)
        return AUTO


def set_language_preference(db: Any, user_id: UUID, language: str) -> str:
    """Persist the preference. ``"auto"`` clears it. Raises ValueError on unknown codes."""
    code = (language or "").strip().lower()
    if code != AUTO and code not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported language: {language!r}")
    from ...models.user_profile import UserProfile

    row = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if row is None:
        row = UserProfile(user_id=user_id, preferences={})
        db.add(row)
    prefs = dict(row.preferences or {})
    if code == AUTO:
        prefs.pop(PREFERENCE_KEY, None)
    else:
        prefs[PREFERENCE_KEY] = code
    row.preferences = prefs  # reassign: in-place JSON mutation is not tracked
    db.commit()
    return code


# --------------------------------------------------------------------------
# Normalisation to English trigger phrases
# --------------------------------------------------------------------------

def _rx(pattern: str) -> "re.Pattern[str]":
    return re.compile(pattern, re.IGNORECASE)


# (pattern, English replacement). Latin-script patterns are written against
# accent-folded text; ordering matters (specific before generic).
_PHRASES: Dict[str, List[Tuple["re.Pattern[str]", str]]] = {
    "es": [(_rx(p), e) for p, e in [
        (r"cuantos dias de vacaciones|cuantas vacaciones|saldo de vacaciones|dias de vacaciones (?:me quedan|restantes|disponibles)|vacaciones (?:restantes|disponibles)|dias libres (?:me quedan|restantes)", "leave balance"),
        (r"(?:solicitar|pedir|tomar|pedirme|quiero) (?:unas? )?(?:vacaciones|dias libres|licencia|permiso)|solicitud de (?:vacaciones|licencia|permiso)|quiero vacaciones|necesito (?:unos )?dias libres", "apply leave"),
        (r"escalar (?:mi |el )?ticket", "escalate my ticket"),
        (r"(?:crear|abrir|levantar|generar) (?:un )?ticket|presentar (?:una )?queja|poner (?:una )?queja|quiero quejarme|\bqueja\b|\breclamo\b", "raise ticket"),
        (r"renunciar|presentar mi renuncia|dejar mi (?:trabajo|empleo)|quiero dimitir|dimitir", "want to resign"),
        (r"recibo de (?:sueldo|nomina)|nomina|talon de pago|comprobante de pago", "payslip"),
        (r"carta (?:de|laboral)|constancia laboral|certificado de trabajo|carta de empleo", "employment letter"),
        (r"reembolso|reintegro|solicitar (?:el )?pago de gastos|informe de gastos|\bgastos\b", "reimbursement"),
        (r"(?:cita|reunion) con (?:rrhh|recursos humanos|rh)", "appointment with hr"),
        (r"teletrabajo|trabajar desde casa|trabajo remoto|trabajar a distancia", "work remotely"),
        (r"cambio de turno|cambiar (?:mi )?turno", "change my shift"),
        (r"politicas?|reglamento|normativa", "policy"),
        (r"beneficios|seguro medico", "benefits"),
        (r"\bhola\b|buenos dias|buenas tardes|buenas noches", "hello"),
        (r"\bgracias\b", "thanks"),
    ]],
    "fr": [(_rx(p), e) for p, e in [
        (r"combien de (?:jours de )?conges|solde de conges|conges (?:restants|disponibles)|jours de conges (?:restants|disponibles)", "leave balance"),
        (r"(?:demander|poser|prendre|faire une demande de) (?:un |des |de )?(?:conges?|jours? de conges?|vacances)|demande de conges?|je veux (?:des )?conges|j'ai besoin de conges?", "apply leave"),
        (r"escalader (?:mon |le )?ticket", "escalate my ticket"),
        (r"(?:creer|ouvrir|faire) un ticket|deposer une plainte|faire une reclamation|\bplainte\b|\breclamation\b", "raise ticket"),
        (r"demissionner|donner ma demission|quitter mon (?:emploi|travail|poste)|\bdemission\b", "want to resign"),
        (r"fiche de paie|bulletin de (?:paie|salaire)|fiche de salaire", "payslip"),
        (r"attestation (?:de travail|d'emploi|employeur)|certificat de travail", "employment letter"),
        (r"remboursement|note de frais|frais professionnels", "reimbursement"),
        (r"rendez-vous avec (?:les |le )?(?:rh|ressources humaines)|rdv avec (?:les )?rh", "appointment with hr"),
        (r"teletravail|travailler (?:a|de) (?:la )?(?:maison|distance)|travail a distance", "work remotely"),
        (r"changement d'(?:equipe|horaire)|changer (?:mon |de )?(?:horaire|equipe|poste)", "change my shift"),
        (r"politique|reglement", "policy"),
        (r"avantages(?: sociaux)?|mutuelle", "benefits"),
        (r"\bbonjour\b|\bsalut\b|\bbonsoir\b", "hello"),
        (r"\bmerci\b", "thanks"),
    ]],
    "de": [(_rx(p), e) for p, e in [
        (r"wie viel(?:e)? (?:urlaubstage|urlaub)\b|resturlaub|urlaubssaldo|urlaubstage (?:ubrig|verbleibend|noch)|verbleibende urlaubstage", "leave balance"),
        (r"urlaub (?:beantragen|nehmen|einreichen)|urlaubsantrag|(?:mochte|moechte|will|brauche|benotige|benoetige) (?:\w+ )?(?:urlaub|freie tage|frei)\b|freinehmen|freie tage", "apply leave"),
        (r"ticket eskalieren", "escalate my ticket"),
        (r"ticket (?:erstellen|eroffnen|aufmachen|anlegen)|beschwerde|\bmelden\b", "raise ticket"),
        (r"kundigen|kundigung|kuendigen|kuendigung|ich will kundigen", "want to resign"),
        (r"gehaltsabrechnung|lohnabrechnung|gehaltsnachweis|entgeltabrechnung|gehaltszettel", "payslip"),
        (r"arbeitszeugnis|arbeitsbescheinigung|beschaftigungsnachweis", "employment letter"),
        (r"erstattung|spesenabrechnung|\bspesen\b|kostenerstattung", "reimbursement"),
        (r"termin (?:mit|bei) (?:der |dem )?(?:hr|personalabteilung|personal)", "appointment with hr"),
        (r"home ?office|von zu hause arbeiten|remote arbeiten|mobiles arbeiten", "work remotely"),
        (r"schichtwechsel|schicht (?:tauschen|wechseln|andern)|meine schicht", "change my shift"),
        (r"richtlinien?|regelung|betriebsvereinbarung", "policy"),
        (r"sozialleistungen|zusatzleistungen|leistungen", "benefits"),
        (r"\bhallo\b|guten (?:morgen|tag|abend)|\bservus\b|\bmoin\b", "hello"),
        (r"\bdanke\b|vielen dank", "thanks"),
    ]],
    # Romanised Hindi
    "hi-latn": [(_rx(p), e) for p, e in [
        (r"kitni (?:chhutti|chutti|leave|chhuttiyan|chuttiyan)|(?:chhutti|chutti|leave)s? (?:kitni )?(?:bachi|baaki|bachi hai|balance)|kitne leave|leave balance", "leave balance"),
        (r"(?:chhutti|chutti|leave) (?:chahiye|chahie|lena|leni|apply|ke liye|chahti|chahta|le sakta|le sakti)|(?:chhutti|chutti) mil", "apply leave"),
        (r"ticket (?:banao|bana|raise|banana|kholna)|shikayat|complaint (?:karni|karna|darj)", "raise ticket"),
        (r"istifa|resign karna|naukri chhod|job chhod|naukri chodni", "want to resign"),
        (r"payslip|salary slip|tankhwah parchi|vetan parchi", "payslip"),
        (r"paise wapas|reimburse|kharcha claim|kharche ka claim", "reimbursement"),
        (r"ghar se kaam|ghar se kam", "work remotely"),
        (r"hr se (?:milna|baat)|hr ke saath (?:appointment|meeting)|hr appointment", "appointment with hr"),
        (r"\bniyam\b|\bnitiyan?\b", "policy"),
        (r"\bnamaste\b|\bnamaskar\b|\bpranam\b", "hello"),
        (r"\bshukriya\b|\bdhanyavad\b|\bdhanyawad\b", "thanks"),
    ]],
    # Devanagari Hindi
    "hi": [(_rx(p), e) for p, e in [
        (r"कितनी छुट्टी|कितनी छुट्टियां|छुट्टियां? (?:बची|बाकी|शेष)|छुट्टी (?:बैलेंस|शेष|बाकी|बची)|लीव बैलेंस", "leave balance"),
        (r"छुट्टी (?:चाहिए|चाहिये|लेनी|लेना|के लिए|अप्लाई|का आवेदन|मिल)|लीव (?:चाहिए|लेनी|लेना|अप्लाई)|अवकाश (?:चाहिए|लेना)", "apply leave"),
        (r"टिकट (?:बनाना|बनाओ|बनाइए|करना|खोलना)|शिकायत", "raise ticket"),
        (r"इस्तीफ़ा|इस्तीफा|नौकरी छोड़|नौकरी छोड", "want to resign"),
        (r"पे ?स्लिप|वेतन पर्ची|सैलरी स्लिप|वेतन पर्चि", "payslip"),
        (r"प्रतिपूर्ति|खर्च का दावा|रिइम्बर्समेंट|रीइम्बर्समेंट", "reimbursement"),
        (r"घर से काम", "work remotely"),
        (r"(?:एचआर|HR) (?:से मिलना|के साथ अपॉइंटमेंट|से बात)|अपॉइंटमेंट", "appointment with hr"),
        (r"नीति|पॉलिसी|नियम", "policy"),
        (r"नमस्ते|नमस्कार", "hello"),
        (r"धन्यवाद|शुक्रिया", "thanks"),
    ]],
    "mr": [(_rx(p), e) for p, e in [
        (r"किती (?:रजा|सुट्ट्या|सुट्टी)|(?:रजा|सुट्टी|सुट्ट्या) (?:शिल्लक|बाकी)", "leave balance"),
        (r"(?:रजा|सुट्टी) (?:हवी|पाहिजे|घ्यायची|घ्यायचं|घ्यायचे|अर्ज|मिळ)|रजेचा अर्ज", "apply leave"),
        (r"तक्रार", "raise ticket"),
        (r"राजीनामा", "want to resign"),
        (r"पगार ?स्लिप|पे ?स्लिप|वेतन पावती", "payslip"),
        (r"प्रतिपूर्ती|खर्चाचा दावा", "reimbursement"),
        (r"घरून काम", "work remotely"),
        (r"धोरण|पॉलिसी", "policy"),
        (r"नमस्कार|नमस्ते", "hello"),
        (r"धन्यवाद", "thanks"),
    ]],
    "ta": [(_rx(p), e) for p, e in [
        (r"எத்தனை (?:நாள்|விடுப்பு|லீவு)|(?:விடுப்பு|லீவு) (?:இருப்பு|மீதம்|பாக்கி)|மீதமுள்ள விடுப்பு", "leave balance"),
        (r"(?:விடுப்பு|லீவு|விடுமுறை) (?:வேண்டும்|எடுக்க|விண்ணப்ப|கிடைக்குமா)|விடுப்பு விண்ணப்பம்", "apply leave"),
        (r"புகார்|டிக்கெட்", "raise ticket"),
        (r"ராஜினாமா|வேலையை விட", "want to resign"),
        (r"சம்பள ?சீட்டு|பே ?ஸ்லிப்|சம்பளச் சீட்டு", "payslip"),
        (r"திருப்பிச் செலுத்த|செலவு கோரிக்கை", "reimbursement"),
        (r"வீட்டிலிருந்து வேலை", "work remotely"),
        (r"கொள்கை|பாலிசி", "policy"),
        (r"வணக்கம்", "hello"),
        (r"நன்றி", "thanks"),
    ]],
}

# Whole-message control words -> canonical English control word.
_CONTROL: Dict[str, Dict[str, set]] = {
    "yes": {
        "es": {"si", "claro", "vale", "de acuerdo", "por favor", "adelante", "correcto", "confirmo", "claro que si", "dale"},
        "fr": {"oui", "ouais", "d'accord", "bien sur", "volontiers", "vas-y", "allez-y", "avec plaisir", "d accord"},
        "de": {"ja", "jawohl", "klar", "gerne", "in ordnung", "mach das", "bitte", "genau", "na klar"},
        "hi": {"haan", "haa", "han", "ha", "ji", "ji haan", "ji ha", "theek hai", "thik hai", "sahi hai", "zaroor", "kar do",
               "kar dijiye", "kar dijie", "bilkul", "हाँ", "हां", "जी", "जी हाँ", "जी हां", "ठीक है", "बिल्कुल", "कर दो", "कर दीजिए", "हो जाए"},
        "mr": {"हो", "होय", "ठीक आहे", "नक्की", "हो करा", "करा", "बरं", "बरे"},
        "ta": {"ஆம்", "ஆமாம்", "சரி", "ஓகே", "செய்யுங்கள்", "செய்", "சரிங்க"},
    },
    "no": {
        "es": {"no", "ahora no", "mas tarde", "luego", "no gracias", "todavia no"},
        "fr": {"non", "pas maintenant", "plus tard", "non merci", "pas encore"},
        "de": {"nein", "nicht jetzt", "spater", "nee", "noch nicht", "nein danke"},
        "hi": {"nahi", "nahin", "nhi", "na", "mat karo", "abhi nahi", "baad mein", "nahi chahiye", "नहीं", "ना", "अभी नहीं",
               "बाद में", "नहीं चाहिए", "मत करो"},
        "mr": {"नाही", "नको", "आत्ता नाही", "नंतर", "आता नको"},
        "ta": {"இல்லை", "வேண்டாம்", "இப்போது வேண்டாம்", "பிறகு"},
    },
    "cancel": {
        "es": {"cancelar", "cancela", "olvidalo", "dejalo", "no importa", "empezar de nuevo", "dejalo asi", "cancelalo"},
        "fr": {"annuler", "annule", "laisse tomber", "oublie ca", "ca ne fait rien", "recommencer", "laissez tomber", "oubliez ca"},
        "de": {"abbrechen", "abbruch", "vergiss es", "egal", "neu anfangen", "vergessen sie es", "stopp"},
        "hi": {"raddh", "radd", "cancel kar do", "rehne do", "rahne do", "chhod do", "chod do", "रद्द", "रद्द करो", "छोड़ो", "रहने दो",
               "छोड़ दो", "रद्द कर दो"},
        "mr": {"रद्द करा", "राहू द्या", "सोडा", "रद्द"},
        "ta": {"ரத்து செய்", "ரத்து", "விடு", "வேண்டாம் விடு", "விடுங்கள்"},
    },
}

# Short slot answers (whole message) -> English words the entity extractors know.
_SLOT_WORDS: Dict[str, Dict[str, str]] = {
    "es": {"enfermedad": "sick", "baja por enfermedad": "sick", "por enfermedad": "sick", "vacaciones": "paid",
           "remunerado": "paid", "con goce de sueldo": "paid", "sin sueldo": "unpaid", "sin goce de sueldo": "unpaid",
           "no remunerado": "unpaid", "teletrabajo": "work from home", "trabajo desde casa": "work from home",
           "en persona": "in person", "presencial": "in person", "llamada": "call", "videollamada": "video",
           "por telefono": "call", "viaje": "travel", "comidas": "meals", "equipo": "equipment", "formacion": "training"},
    "fr": {"maladie": "sick", "conge maladie": "sick", "arret maladie": "sick", "conge paye": "paid", "conges payes": "paid",
           "vacances": "paid", "sans solde": "unpaid", "conge sans solde": "unpaid", "teletravail": "work from home",
           "en personne": "in person", "en presentiel": "in person", "appel": "call", "par telephone": "call",
           "visio": "video", "video": "video", "voyage": "travel", "repas": "meals", "equipement": "equipment",
           "formation": "training"},
    "de": {"krank": "sick", "krankheit": "sick", "krankheitsurlaub": "sick", "krankmeldung": "sick", "bezahlt": "paid",
           "bezahlter urlaub": "paid", "urlaub": "paid", "unbezahlt": "unpaid", "unbezahlter urlaub": "unpaid",
           "homeoffice": "work from home", "home office": "work from home", "personlich": "in person", "vor ort": "in person",
           "anruf": "call", "telefonisch": "call", "videoanruf": "video", "videokonferenz": "video", "reise": "travel",
           "essen": "meals", "ausrustung": "equipment", "schulung": "training"},
    "hi": {"bimari": "sick", "bimar": "sick", "बीमारी": "sick", "बीमार": "sick", "paid": "paid", "वेतन सहित": "paid",
           "सवेतन": "paid", "bina vetan": "unpaid", "बिना वेतन": "unpaid", "अवैतनिक": "unpaid",
           "ghar se kaam": "work from home", "घर से काम": "work from home", "आमने-सामने": "in person",
           "सामने": "in person", "फोन": "call", "कॉल": "call", "वीडियो": "video", "यात्रा": "travel", "खाना": "meals",
           "प्रशिक्षण": "training", "उपकरण": "equipment"},
    "mr": {"आजारपण": "sick", "आजारी": "sick", "सशुल्क": "paid", "पगारी": "paid", "बिनपगारी": "unpaid", "विना पगार": "unpaid",
           "घरून काम": "work from home", "प्रत्यक्ष": "in person", "कॉल": "call", "व्हिडिओ": "video", "प्रवास": "travel",
           "जेवण": "meals", "प्रशिक्षण": "training", "उपकरणे": "equipment"},
    "ta": {"உடல்நலக்குறைவு": "sick", "நோய்": "sick", "சம்பளத்துடன்": "paid", "சம்பளமில்லா": "unpaid",
           "வீட்டிலிருந்து வேலை": "work from home", "நேரில்": "in person", "அழைப்பு": "call", "வீடியோ": "video",
           "பயணம்": "travel", "உணவு": "meals", "பயிற்சி": "training", "உபகரணம்": "equipment"},
}

# Relative-date words used while a flow is asking for a date.
_DATE_WORDS: Dict[str, List[Tuple["re.Pattern[str]", str]]] = {
    "es": [(_rx(r"\bpasado manana\b"), "day after tomorrow"), (_rx(r"\bmanana\b"), "tomorrow"), (_rx(r"\bhoy\b"), "today"),
           (_rx(r"\bproxima semana\b|\bla semana que viene\b"), "next week")],
    "fr": [(_rx(r"\bapres-demain\b"), "day after tomorrow"), (_rx(r"\bdemain\b"), "tomorrow"),
           (_rx(r"\baujourd'?hui\b"), "today"), (_rx(r"\bsemaine prochaine\b"), "next week")],
    "de": [(_rx(r"\bubermorgen\b"), "day after tomorrow"), (_rx(r"\bmorgen\b"), "tomorrow"), (_rx(r"\bheute\b"), "today"),
           (_rx(r"\bnachste woche\b"), "next week")],
    "hi": [(_rx(r"\baaj\b|आज"), "today"), (_rx(r"अगले हफ्ते|अगले सप्ताह|\bagle hafte\b"), "next week")],
    "mr": [(_rx(r"उद्या"), "tomorrow"), (_rx(r"आज"), "today")],
    "ta": [(_rx(r"நாளை"), "tomorrow"), (_rx(r"இன்று"), "today")],
}

_INDIC = {"hi", "mr", "ta"}


def _strip_punct(text: str) -> str:
    return re.sub(r"[\s.!,;:?¿¡।]+$|^[\s.!,;:?¿¡।]+", "", text or "")


def _control_key(text: str, lang: str) -> str:
    t = _strip_punct((text or "").strip().lower())
    return t if lang in _INDIC else fold_latin(t)


def canonical_control_word(text: str, lang: str) -> Optional[str]:
    """"si" / "oui" / "haan" -> "yes", "annuler" -> "cancel". None when not a bare control word."""
    if lang == "en" or lang not in SUPPORTED_LANGUAGES:
        return None
    key = _control_key(text, lang)
    if not key or len(key) > 40:
        return None
    # Hindi written in Latin script shares the "hi" word list.
    for word, table in _CONTROL.items():
        words = table.get(lang, set())
        if key in {_control_key(w, lang) for w in words}:
            return word
    return None


def _phrase_tables(lang: str, text: str) -> List[List[Tuple["re.Pattern[str]", str]]]:
    if lang == "hi":
        tables = [_PHRASES["hi"]]
        if not _DEVANAGARI_RE.search(text):
            tables = [_PHRASES["hi-latn"]]
        return tables
    return [_PHRASES[lang]] if lang in _PHRASES else []


def normalise_to_english(text: str, lang: str) -> Tuple[str, bool]:
    """Return ``(english_hint_text, changed)`` for keyword-based intent detection.

    Whole-message control words become "yes" / "no" / "cancel". Otherwise known HR phrases
    are substituted by the English trigger phrases the intent code recognises; the rest of
    the sentence is left alone. English input is returned unchanged.
    """
    if not text or lang == "en" or lang not in SUPPORTED_LANGUAGES:
        return text, False
    control = canonical_control_word(text, lang)
    if control:
        return control, True
    work = text if lang in _INDIC else fold_latin(text)
    changed = False
    for table in _phrase_tables(lang, text):
        for rx, english in table:
            new, n = rx.subn(english, work)
            if n:
                work, changed = new, True
    if changed and re.search(r"\b(?:policy|benefits)\b", work):
        # A question *about* a policy must not start a flow ("política de teletrabajo").
        for trigger, neutral in (("work remotely", "remote work"), ("change my shift", "shift"),
                                 ("apply leave", "leave"), ("raise ticket", "ticket"),
                                 ("reimbursement", "expense")):
            work = work.replace(trigger, neutral)
    return (work, True) if changed else (text, False)


def normalise_slot_answer(text: str, lang: str, last_question: Optional[str] = None) -> Tuple[str, bool]:
    """Normalise a *flow answer* (leave type, mode, relative date, yes/no) to English.

    Free-text slots (issue, reason, description, topic...) are returned untouched so the
    employee's own words are stored on the ticket / request.
    """
    if not text or lang == "en" or lang not in SUPPORTED_LANGUAGES:
        return text, False
    control = canonical_control_word(text, lang)
    if control in ("yes", "no"):
        return control, True
    key = _control_key(text, lang)
    words = _SLOT_WORDS.get(lang, {})
    for phrase, english in words.items():
        if key == _control_key(phrase, lang):
            return english, True
    if last_question and "date" in last_question:
        work = text if lang in _INDIC else fold_latin(text)
        changed = False
        for rx, english in _DATE_WORDS.get(lang, []):
            work, n = rx.subn(english, work)
            changed = changed or bool(n)
        if changed:
            return work, True
    return text, False


def llm_translate_to_english(text: str, lang: str) -> Optional[str]:
    """Live-model fallback: translate to English for intent routing. None when unavailable."""
    try:
        from ...ai_client import get_ai_client, is_live

        if not is_live() or lang == "en":
            return None
        client = get_ai_client()
        resp = client.chat_completion(
            messages=[
                {"role": "system", "content": (
                    "Translate the user's HR chat message into plain English. Output only the translation; "
                    "keep names, numbers and dates unchanged. Do not answer the message."
                )},
                {"role": "user", "content": text[:600]},
            ],
            temperature=0.0,
            max_tokens=120,
        )
        out = (resp["choices"][0]["message"]["content"] or "").strip()
        return out or None
    except Exception:
        logger.info("LLM translation to English unavailable", exc_info=True)
        return None


# --------------------------------------------------------------------------
# Live-model directive
# --------------------------------------------------------------------------

def reply_language_directive(code: str, *, romanised: bool = False) -> str:
    """System-prompt instruction making a live model answer in ``code``."""
    name = language_name(code)
    if code == "hi" and romanised:
        style = "Hindi written in Latin script (Hinglish), matching the employee's style"
    else:
        style = name
    return (
        f"LANGUAGE: Write your entire reply in {style}. Keep employee names, policy document titles, "
        "citations such as [Source 1], source file names, ticket references and numbers exactly as given, "
        "untranslated. Do not mention these instructions."
    )

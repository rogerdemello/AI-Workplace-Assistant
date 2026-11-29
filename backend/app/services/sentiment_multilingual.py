"""Small multilingual / colloquial sentiment lexicon: Hinglish, French and extra English HR phrases.

Not a translation layer: a phrase list with signed weights that is added to the
English lexicon score so obvious distress in "Mujhe bahut tension ho rahi hai" or
"Je suis epuise et stresse" is no longer scored neutral. Coverage is deliberately
basic and is documented as such; a labelled in-domain evaluation set is the next step.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, Tuple

# phrase -> weight (-1..1). Matched on accent-stripped lower-case text, whole words.
_NEGATIVE_PHRASES: Dict[str, float] = {
    # Hinglish
    "accha nahi": -0.4, "achha nahi": -0.4, "theek nahi": -0.4, "pasand nahi": -0.4,
    "bahut tension": -0.6, "tension ho": -0.5, "tension me": -0.5, "pareshan karta": -0.6,
    "pareshan karti": -0.6, "pareshan kar": -0.6, "pareshan hu": -0.5, "pareshan": -0.45,
    "pareshaan": -0.45, "pareshani": -0.45, "dukhi": -0.5, "udaas": -0.5, "thak gaya": -0.45,
    "thak gayi": -0.45, "thak gaye": -0.45, "thaka hua": -0.4, "thak chuka": -0.45, "gussa": -0.45,
    "tang aa": -0.5, "tang kar": -0.5, "bahut bura": -0.6, "bekar": -0.4, "bakwas": -0.45,
    "ghutan": -0.55, "chinta": -0.4, "darr lag": -0.5, "dar lag": -0.5, "rona aa": -0.55,
    "ro raha": -0.5, "ro rahi": -0.5, "kaam ka bojh": -0.5, "bahut zyada kaam": -0.5,
    "manager bahut": -0.2, "burnout": -0.5, "toxic": -0.6,
    # French
    "epuise": -0.55, "epuisee": -0.55, "stresse": -0.5, "stressee": -0.5, "fatigue": -0.4,
    "fatiguee": -0.4, "triste": -0.5, "deprime": -0.6, "deprimee": -0.6, "harcele": -0.7,
    "harcelement": -0.7, "injuste": -0.5, "decu": -0.5, "decue": -0.5, "en colere": -0.5,
    "j en ai marre": -0.6, "marre": -0.45, "angoisse": -0.55, "anxieux": -0.5, "anxieuse": -0.5,
    "surcharge de travail": -0.5, "pas content": -0.45, "mal traite": -0.6,
    # Spanish
    "agotado": -0.55, "agotada": -0.55, "estresado": -0.5, "estresada": -0.5, "estres": -0.45, "triste": -0.5,
    "deprimido": -0.6, "deprimida": -0.6, "acoso": -0.7, "acosado": -0.7, "acosada": -0.7, "injusto": -0.5,
    "frustrado": -0.5, "frustrada": -0.5, "harto": -0.55, "harta": -0.55, "ansiedad": -0.55, "agobiado": -0.55,
    "agobiada": -0.55, "sobrecarga de trabajo": -0.5, "no puedo mas": -0.7, "me siento mal": -0.5, "muy mal": -0.5,
    "mal trato": -0.6, "me siento solo": -0.5, "me siento sola": -0.5, "quemado": -0.55, "quemada": -0.55,
    # German
    "erschopft": -0.55, "gestresst": -0.5, "stress": -0.4, "traurig": -0.5, "deprimiert": -0.6, "mobbing": -0.7,
    "belastigt": -0.7, "belastigung": -0.7, "ungerecht": -0.5, "frustriert": -0.5, "uberlastet": -0.55,
    "uberfordert": -0.55, "angst": -0.5, "ich kann nicht mehr": -0.7, "fuhle mich schlecht": -0.5, "burnout": -0.5,
    "zu viel arbeit": -0.5, "schlecht behandelt": -0.6, "einsam": -0.5, "wutend": -0.45,
    # Hindi (Devanagari)
    "परेशान": -0.45, "दुखी": -0.5, "उदास": -0.5, "थक गया": -0.45, "थक गई": -0.45, "गुस्सा": -0.45, "तनाव": -0.5,
    "चिंता": -0.4, "डर लग": -0.5, "बहुत बुरा": -0.6, "परेशानी": -0.45, "प्रताड़ित": -0.7, "उत्पीड़न": -0.7,
    "अकेला": -0.45, "अकेली": -0.45, "काम का बोझ": -0.5, "बहुत ज़्यादा काम": -0.5, "बहुत ज्यादा काम": -0.5,
    "सहन नहीं": -0.6,
    # Marathi
    "त्रास": -0.5, "दुःखी": -0.5, "थकलो": -0.45, "थकले": -0.45, "ताण": -0.5, "काळजी": -0.4, "भीती": -0.5,
    "खूप वाईट": -0.6, "छळ": -0.7, "एकटा": -0.45, "एकटी": -0.45, "कामाचा ताण": -0.55, "सहन होत नाही": -0.6,
    # Tamil
    "மன அழுத்தம்": -0.55, "சோகம்": -0.5, "கவலை": -0.45, "சோர்வு": -0.45, "கோபம்": -0.45, "பயம்": -0.45,
    "மிகவும் மோசம்": -0.6, "துன்புறுத்தல்": -0.7, "தனிமை": -0.45, "வேலைப்பளு": -0.5, "தாங்க முடியவில்லை": -0.6,
    # English gaps found in the audit
    "burned out": -0.6, "burnt out": -0.6, "can't take it anymore": -0.7, "cannot take it anymore": -0.7,
    "can't cope": -0.6, "harassing me": -0.7, "harassing": -0.5, "feel unsafe": -0.7, "unsafe": -0.45,
    "bullying": -0.6, "bullied": -0.6, "discriminat": -0.5, "overworked": -0.5, "too much work": -0.45,
    "dread going": -0.5, "dreading": -0.4, "ignored": -0.35, "micromanag": -0.4, "humiliat": -0.6,
}
_POSITIVE_PHRASES: Dict[str, float] = {
    # Hinglish
    "bahut accha": 0.6, "bahut achha": 0.6, "accha laga": 0.5, "achha laga": 0.5, "badhiya": 0.5,
    "zabardast": 0.6, "shukriya": 0.5, "dhanyavaad": 0.5, "dhanyavad": 0.5, "khush": 0.5,
    "maza aa": 0.5, "mast": 0.35, "kamaal": 0.5,
    # French
    "merci": 0.5, "genial": 0.6, "heureux": 0.5, "heureuse": 0.5, "content": 0.4, "contente": 0.4,
    "parfait": 0.6, "excellent": 0.6, "satisfait": 0.5, "satisfaite": 0.5, "super": 0.4,
    # Spanish
    "muchas gracias": 0.6, "gracias": 0.5, "genial": 0.6, "feliz": 0.5, "contento": 0.5, "contenta": 0.5,
    "perfecto": 0.6, "excelente": 0.6, "fantastico": 0.6, "me encanta": 0.6, "muy bien": 0.5, "satisfecho": 0.5,
    # German
    "vielen dank": 0.6, "danke": 0.5, "toll": 0.5, "gluklich": 0.5, "zufrieden": 0.5, "perfekt": 0.6,
    "ausgezeichnet": 0.6, "wunderbar": 0.6, "super": 0.4, "freue mich": 0.5, "sehr gut": 0.5,
    # Hindi (Devanagari)
    "धन्यवाद": 0.5, "शुक्रिया": 0.5, "बहुत अच्छा": 0.6, "खुश": 0.5, "बढ़िया": 0.5, "बढिया": 0.5, "शानदार": 0.6,
    "मज़ा आ": 0.5, "बेहतरीन": 0.6,
    # Marathi
    "आभारी": 0.5, "खूप छान": 0.6, "आनंदी": 0.5, "मस्त": 0.4, "उत्तम": 0.5,
    # Tamil
    "நன்றி": 0.5, "மகிழ்ச்சி": 0.5, "மிகவும் நல்ல": 0.6, "அருமை": 0.6, "சிறப்பு": 0.5,
}


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).lower()
    t = t.replace("’", "'").replace("'", " ") if False else t.replace("’", "'")
    return re.sub(r"\s+", " ", t)


def _compile(phrases: Dict[str, float]):
    out = []
    for phrase, weight in sorted(phrases.items(), key=lambda kv: -len(kv[0])):
        folded = _fold(phrase)
        # Allow a trailing stem for phrases like "discriminat" / "micromanag".
        stem = folded.endswith(("discriminat", "micromanag", "humiliat"))
        pattern = r"(?<![a-z])" + re.escape(folded) + (r"[a-z]*" if stem else r"(?![a-z])")
        out.append((re.compile(pattern), weight))
    return out


_NEG = _compile(_NEGATIVE_PHRASES)
_POS = _compile(_POSITIVE_PHRASES)


def multilingual_score(text: str) -> Tuple[float, list]:
    """Signed adjustment in -1..1 plus the phrases that matched."""
    t = _fold(text)
    if not t:
        return 0.0, []
    hits: list = []
    total = 0.0
    for rx, weight in _NEG:
        for m in rx.finditer(t):
            total += weight
            hits.append(m.group(0))
            t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]  # do not double count
    for rx, weight in _POS:
        for m in rx.finditer(t):
            total += weight
            hits.append(m.group(0))
            t = t[: m.start()] + " " * (m.end() - m.start()) + t[m.end():]
    return max(-1.0, min(1.0, total)), hits

"""Translated templates for MARK's fixed (deterministic) chat replies.

The conversation code produces its fixed replies in English. When the reply language is
not English, ``localize_reply`` maps each known English reply onto the catalogue entry
for that language. Placeholders ({start}, {ref}, ...) carry user data and identifiers
through unchanged; policy citations, source titles, names and reference numbers are
never translated. Unknown text (for example a model-written answer) is returned as is.

Languages: hi (Devanagari), es, fr, de, mr, ta. English is the source language.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

LANGS = ("hi", "es", "fr", "de", "mr", "ta")

# key -> (english, {lang: translation})
_E: Dict[str, Tuple[str, Dict[str, str]]] = {}


def _add(key: str, en: str, hi: str, es: str, fr: str, de: str, mr: str, ta: str) -> None:
    _E[key] = (en, {"hi": hi, "es": es, "fr": fr, "de": de, "mr": mr, "ta": ta})


# ---------------------------------------------------------------- leave flow
_add("leave_start", "Sure — what start date should I use? (YYYY-MM-DD works great.)",
     "ज़रूर — शुरुआती तारीख क्या रखूँ? (YYYY-MM-DD सबसे अच्छा रहेगा।)",
     "Claro, ¿qué fecha de inicio uso? (YYYY-MM-DD funciona muy bien.)",
     "Bien sûr — quelle date de début dois-je utiliser ? (AAAA-MM-JJ convient très bien.)",
     "Gern — welches Startdatum soll ich verwenden? (JJJJ-MM-TT passt gut.)",
     "नक्कीच — सुरुवातीची तारीख कोणती घेऊ? (YYYY-MM-DD सर्वोत्तम.)",
     "சரி — தொடக்கத் தேதி என்ன? (YYYY-MM-DD வடிவம் சிறந்தது.)")
_add("leave_end", "What end date works?",
     "अंतिम तारीख क्या रहेगी?", "¿Qué fecha de fin te viene bien?", "Quelle date de fin vous convient ?",
     "Welches Enddatum passt?", "शेवटची तारीख कोणती?", "முடிவுத் தேதி என்ன?")
_add("noted_end", "Noted {start}. What end date works?",
     "{start} नोट कर लिया। अंतिम तारीख क्या रहेगी?", "Anotado {start}. ¿Qué fecha de fin te viene bien?",
     "C'est noté pour le {start}. Quelle date de fin vous convient ?", "{start} notiert. Welches Enddatum passt?",
     "{start} नोंदवले. शेवटची तारीख कोणती?", "{start} குறிக்கப்பட்டது. முடிவுத் தேதி என்ன?")
_add("leave_type", "Which type of leave is this — paid, sick, work from home, or unpaid?",
     "यह किस प्रकार की छुट्टी है — सवेतन, बीमारी, घर से काम, या बिना वेतन?",
     "¿Qué tipo de permiso es: remunerado, por enfermedad, teletrabajo o sin sueldo?",
     "De quel type de congé s'agit-il : payé, maladie, télétravail ou sans solde ?",
     "Um welche Art von Abwesenheit handelt es sich — bezahlt, krank, Homeoffice oder unbezahlt?",
     "ही कोणत्या प्रकारची रजा आहे — सशुल्क, आजारपण, घरून काम की बिनपगारी?",
     "இது எந்த வகை விடுப்பு — ஊதியத்துடன், நோய், வீட்டிலிருந்து வேலை, அல்லது ஊதியமின்றி?")
_add("leave_reason", "Got it — what's the reason for this leave?",
     "ठीक है — इस छुट्टी का कारण क्या है?", "Entendido, ¿cuál es el motivo de este permiso?",
     "Compris — quel est le motif de ce congé ?", "Verstanden — was ist der Grund für diese Abwesenheit?",
     "ठीक आहे — या रजेचे कारण काय?", "சரி — இந்த விடுப்புக்கான காரணம் என்ன?")
_add("end_invalid", "That end date looks earlier than the start date. What's the correct end date?",
     "अंतिम तारीख शुरुआती तारीख से पहले लग रही है। सही अंतिम तारीख क्या है?",
     "Esa fecha de fin es anterior a la de inicio. ¿Cuál es la fecha de fin correcta?",
     "Cette date de fin est antérieure à la date de début. Quelle est la bonne date de fin ?",
     "Dieses Enddatum liegt vor dem Startdatum. Wie lautet das richtige Enddatum?",
     "शेवटची तारीख सुरुवातीच्या तारखेपूर्वीची दिसते. योग्य शेवटची तारीख कोणती?",
     "முடிவுத் தேதி தொடக்கத் தேதிக்கு முன்பாக உள்ளது. சரியான முடிவுத் தேதி என்ன?")
_add("max60", "Leave requests can't exceed 60 days. Could you adjust the dates?",
     "छुट्टी का अनुरोध 60 दिनों से अधिक नहीं हो सकता। क्या आप तारीखें बदल सकते हैं?",
     "Las solicitudes de permiso no pueden superar los 60 días. ¿Puedes ajustar las fechas?",
     "Une demande de congé ne peut pas dépasser 60 jours. Pouvez-vous ajuster les dates ?",
     "Anträge dürfen 60 Tage nicht überschreiten. Könntest du die Daten anpassen?",
     "रजेची विनंती 60 दिवसांपेक्षा जास्त असू शकत नाही. कृपया तारखा बदलाल का?",
     "விடுப்பு கோரிக்கை 60 நாட்களைத் தாண்டக்கூடாது. தேதிகளை மாற்ற முடியுமா?")
_add("start_invalid", "Start dates can't be more than 1 day in the past. Please use today or a future date.",
     "शुरुआती तारीख 1 दिन से ज़्यादा पुरानी नहीं हो सकती। कृपया आज या भविष्य की तारीख दें।",
     "La fecha de inicio no puede ser anterior a ayer. Usa hoy o una fecha futura.",
     "La date de début ne peut pas remonter à plus d'un jour. Utilisez aujourd'hui ou une date future.",
     "Das Startdatum darf höchstens 1 Tag in der Vergangenheit liegen. Bitte nimm heute oder ein späteres Datum.",
     "सुरुवातीची तारीख 1 दिवसापेक्षा जुनी असू शकत नाही. कृपया आजची किंवा पुढची तारीख द्या.",
     "தொடக்கத் தேதி 1 நாளுக்கு மேல் கடந்ததாக இருக்கக்கூடாது. இன்றோ எதிர்காலத் தேதியோ கொடுங்கள்.")
_add("dates_format", "Please use valid dates in YYYY-MM-DD format.",
     "कृपया YYYY-MM-DD प्रारूप में सही तारीखें दें।", "Usa fechas válidas en formato AAAA-MM-DD.",
     "Veuillez utiliser des dates valides au format AAAA-MM-JJ.", "Bitte gib gültige Daten im Format JJJJ-MM-TT an.",
     "कृपया YYYY-MM-DD स्वरूपात योग्य तारखा द्या.", "YYYY-MM-DD வடிவில் சரியான தேதிகளைக் கொடுங்கள்.")
_add("almost_dates", "Almost there — just need both dates in YYYY-MM-DD format to submit.",
     "लगभग हो गया — जमा करने के लिए बस दोनों तारीखें YYYY-MM-DD प्रारूप में चाहिए।",
     "Casi listo: solo necesito ambas fechas en formato AAAA-MM-DD para enviar.",
     "Presque terminé — il me faut juste les deux dates au format AAAA-MM-JJ pour envoyer.",
     "Fast geschafft — ich brauche nur beide Daten im Format JJJJ-MM-TT zum Absenden.",
     "जवळपास झाले — सादर करण्यासाठी फक्त दोन्ही तारखा YYYY-MM-DD स्वरूपात हव्यात.",
     "கிட்டத்தட்ட முடிந்தது — சமர்ப்பிக்க இரு தேதிகளும் YYYY-MM-DD வடிவில் தேவை.")
_add("end_before_start", "The end date looks earlier than the start date. Can you double-check the end date?",
     "अंतिम तारीख शुरुआती तारीख से पहले लग रही है। क्या आप एक बार फिर जाँच सकते हैं?",
     "La fecha de fin parece anterior a la de inicio. ¿Puedes revisarla?",
     "La date de fin semble antérieure à la date de début. Pouvez-vous la vérifier ?",
     "Das Enddatum liegt vor dem Startdatum. Kannst du es bitte prüfen?",
     "शेवटची तारीख सुरुवातीच्या तारखेपूर्वीची दिसते. कृपया पुन्हा तपासाल का?",
     "முடிவுத் தேதி தொடக்கத் தேதிக்கு முன்பாக உள்ளது. மீண்டும் சரிபார்க்க முடியுமா?")
_add("overlap", "You already have leave from {s} to {e}. Do you still want to proceed?",
     "आपकी {s} से {e} तक पहले से छुट्टी है। क्या आप फिर भी आगे बढ़ना चाहते हैं?",
     "Ya tienes un permiso del {s} al {e}. ¿Quieres continuar de todos modos?",
     "Vous avez déjà un congé du {s} au {e}. Voulez-vous quand même continuer ?",
     "Du hast bereits Abwesenheit vom {s} bis {e}. Möchtest du trotzdem fortfahren?",
     "तुमची {s} ते {e} अशी रजा आधीच आहे. तरीही पुढे जायचे आहे का?",
     "{s} முதல் {e} வரை ஏற்கனவே விடுப்பு உள்ளது. இருந்தாலும் தொடரவா?")
_add("long_leave", "That's a {days}-day leave request. Long leaves usually need extra approval. Are you sure you want to proceed?",
     "यह {days} दिन की छुट्टी का अनुरोध है। लंबी छुट्टियों के लिए आमतौर पर अतिरिक्त मंज़ूरी चाहिए। क्या आप आगे बढ़ना चाहते हैं?",
     "Es una solicitud de {days} días. Los permisos largos suelen requerir aprobación adicional. ¿Seguro que quieres continuar?",
     "C'est une demande de {days} jours. Les longs congés demandent en général une validation supplémentaire. Voulez-vous vraiment continuer ?",
     "Das ist ein Antrag über {days} Tage. Lange Abwesenheiten brauchen meist eine zusätzliche Genehmigung. Möchtest du wirklich fortfahren?",
     "ही {days} दिवसांची रजा आहे. मोठ्या रजेसाठी सहसा अतिरिक्त मंजुरी लागते. खात्रीने पुढे जायचे आहे का?",
     "இது {days} நாள் விடுப்பு கோரிக்கை. நீண்ட விடுப்புக்கு கூடுதல் ஒப்புதல் தேவைப்படலாம். தொடர விரும்புகிறீர்களா?")
_add("no_long", "Got it, I won't submit the long leave request.",
     "ठीक है, मैं लंबी छुट्टी का अनुरोध जमा नहीं करूँगा।", "Entendido, no enviaré la solicitud de permiso largo.",
     "Compris, je n'enverrai pas la demande de long congé.", "Verstanden, ich reiche den langen Antrag nicht ein.",
     "ठीक आहे, मी लांब रजेची विनंती सादर करणार नाही.", "சரி, நீண்ட விடுப்பு கோரிக்கையை சமர்ப்பிக்க மாட்டேன்.")
_add("no_overlap", "Got it, I won't submit the overlapping leave request.",
     "ठीक है, मैं टकराने वाली छुट्टी का अनुरोध जमा नहीं करूँगा।", "Entendido, no enviaré la solicitud que se solapa.",
     "Compris, je n'enverrai pas la demande de congé qui chevauche.", "Verstanden, ich reiche den überlappenden Antrag nicht ein.",
     "ठीक आहे, मी आधीच्या रजेशी जुळणारी विनंती सादर करणार नाही.", "சரி, ஏற்கனவே உள்ள விடுப்புடன் மோதும் கோரிக்கையை சமர்ப்பிக்க மாட்டேன்.")
_add("leave_save_fail", "Something went wrong saving your leave request. Please try again.",
     "आपकी छुट्टी का अनुरोध सहेजते समय कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें।",
     "Algo salió mal al guardar tu solicitud de permiso. Inténtalo de nuevo.",
     "Un problème est survenu lors de l'enregistrement de votre demande de congé. Veuillez réessayer.",
     "Beim Speichern deines Antrags ist etwas schiefgelaufen. Bitte versuche es erneut.",
     "तुमची रजेची विनंती जतन करताना काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.",
     "உங்கள் விடுப்பு கோரிக்கையைச் சேமிக்கும்போது பிழை ஏற்பட்டது. மீண்டும் முயற்சிக்கவும்.")
_add("leave_done", "Done! {days}-day {ltype} leave from {start} to {end} submitted. Your manager will review it soon. 🗓️",
     "हो गया! {start} से {end} तक {days} दिन की {ltype} छुट्टी जमा हो गई। आपके मैनेजर जल्द ही इसकी समीक्षा करेंगे। 🗓️",
     "¡Listo! Permiso ({ltype}) de {days} días del {start} al {end} enviado. Tu responsable lo revisará pronto. 🗓️",
     "C'est fait ! Congé ({ltype}) de {days} jours du {start} au {end} envoyé. Votre manager l'examinera bientôt. 🗓️",
     "Erledigt! Antrag ({ltype}) über {days} Tage vom {start} bis {end} eingereicht. Deine Führungskraft prüft ihn bald. 🗓️",
     "झाले! {start} ते {end} या काळातील {days} दिवसांची {ltype} रजा सादर झाली. तुमचे व्यवस्थापक लवकरच पाहतील. 🗓️",
     "முடிந்தது! {start} முதல் {end} வரை {days} நாள் {ltype} விடுப்பு சமர்ப்பிக்கப்பட்டது. உங்கள் மேலாளர் விரைவில் பரிசீலிப்பார். 🗓️")
LEAVE_EMPATHY_EN = " Take care and get well soon. 🩹"
LEAVE_EMPATHY = {
    "hi": " अपना ध्यान रखें, जल्दी ठीक हो जाइए। 🩹", "es": " Cuídate y que te mejores pronto. 🩹",
    "fr": " Prenez soin de vous, bon rétablissement. 🩹", "de": " Pass auf dich auf und gute Besserung. 🩹",
    "mr": " काळजी घ्या, लवकर बरे व्हा. 🩹", "ta": " உடல்நலத்தைப் பார்த்துக்கொள்ளுங்கள், விரைவில் குணமடையுங்கள். 🩹",
}
LEAVE_TYPES = {
    "paid": {"hi": "सवेतन", "es": "remunerado", "fr": "payé", "de": "bezahlt", "mr": "सशुल्क", "ta": "ஊதியத்துடன்"},
    "sick": {"hi": "बीमारी", "es": "por enfermedad", "fr": "maladie", "de": "Krankheit", "mr": "आजारपण", "ta": "நோய்"},
    "work from home": {"hi": "घर से काम", "es": "teletrabajo", "fr": "télétravail", "de": "Homeoffice", "mr": "घरून काम", "ta": "வீட்டிலிருந்து வேலை"},
    "unpaid": {"hi": "बिना वेतन", "es": "sin sueldo", "fr": "sans solde", "de": "unbezahlt", "mr": "बिनपगारी", "ta": "ஊதியமின்றி"},
}
_add("leave_balance_none", "You haven't taken any leave yet this year 🎉 You have **{n} days** available. Want to apply for some?",
     "इस साल आपने अभी तक कोई छुट्टी नहीं ली 🎉 आपके पास **{n} दिन** उपलब्ध हैं। क्या आप छुट्टी के लिए आवेदन करना चाहेंगे?",
     "Este año aún no has tomado ningún permiso 🎉 Tienes **{n} días** disponibles. ¿Quieres solicitar alguno?",
     "Vous n'avez pas encore pris de congé cette année 🎉 Il vous reste **{n} jours**. Voulez-vous en demander ?",
     "Du hast dieses Jahr noch keinen Urlaub genommen 🎉 Dir stehen **{n} Tage** zur Verfügung. Möchtest du welchen beantragen?",
     "या वर्षी तुम्ही अजून रजा घेतलेली नाही 🎉 तुमच्याकडे **{n} दिवस** उपलब्ध आहेत. रजेसाठी अर्ज करायचा का?",
     "இந்த ஆண்டு நீங்கள் இன்னும் விடுப்பு எடுக்கவில்லை 🎉 உங்களிடம் **{n} நாட்கள்** உள்ளன. விண்ணப்பிக்க விரும்புகிறீர்களா?")
_add("leave_balance_used", "You've used **{used} of {total} days** so far this year, leaving **{rem} days** to go.",
     "इस साल अब तक आपने **{total} में से {used} दिन** उपयोग किए हैं, यानी **{rem} दिन** बाकी हैं।",
     "Este año has usado **{used} de {total} días**; te quedan **{rem} días**.",
     "Vous avez utilisé **{used} jours sur {total}** cette année ; il vous en reste **{rem}**.",
     "Du hast dieses Jahr **{used} von {total} Tagen** genommen, **{rem} Tage** sind noch übrig.",
     "या वर्षी आतापर्यंत तुम्ही **{total} पैकी {used} दिवस** वापरले आहेत, **{rem} दिवस** शिल्लक आहेत.",
     "இந்த ஆண்டு இதுவரை **{total} நாட்களில் {used}** பயன்படுத்தியுள்ளீர்கள்; **{rem} நாட்கள்** மீதமுள்ளன.")
_add("pending_note", " ({p} leave request{s} still pending approval)",
     " ({p} छुट्टी अनुरोध अभी मंज़ूरी के लिए लंबित हैं)", " ({p} solicitud(es) de permiso pendiente(s) de aprobación)",
     " ({p} demande(s) de congé en attente d'approbation)", " ({p} Antrag/Anträge noch zur Genehmigung offen)",
     " ({p} रजेच्या विनंत्या अजून मंजुरीसाठी प्रलंबित)", " ({p} விடுப்பு கோரிக்கைகள் இன்னும் ஒப்புதலுக்காக நிலுவையில்)")

# ---------------------------------------------------------------- ticket flow
_add("ticket_issue", "That sounds frustrating 😔 Can you tell me what happened?",
     "यह सुनकर बुरा लगा 😔 क्या आप बता सकते हैं कि क्या हुआ?", "Eso suena frustrante 😔 ¿Puedes contarme qué pasó?",
     "Ça semble frustrant 😔 Pouvez-vous me dire ce qui s'est passé ?", "Das klingt frustrierend 😔 Kannst du mir erzählen, was passiert ist?",
     "हे ऐकून वाईट वाटले 😔 नेमके काय झाले ते सांगाल का?", "இது வருத்தமளிக்கிறது 😔 என்ன நடந்தது என்று சொல்ல முடியுமா?")
_add("ticket_against", "Is this about a specific person or role? A name is fine.",
     "क्या यह किसी खास व्यक्ति या भूमिका के बारे में है? नाम बताना ठीक रहेगा।",
     "¿Se trata de una persona o un puesto concreto? Un nombre está bien.",
     "Cela concerne-t-il une personne ou un rôle précis ? Un nom suffit.",
     "Geht es um eine bestimmte Person oder Rolle? Ein Name genügt.",
     "हे एखाद्या विशिष्ट व्यक्ती किंवा पदाबद्दल आहे का? नाव सांगितले तरी चालेल.",
     "இது ஒரு குறிப்பிட்ட நபர் அல்லது பொறுப்பு பற்றியதா? பெயர் சொன்னால் போதும்.")
_add("ticket_anon", "Do you want to keep this anonymous? (yes / no)",
     "क्या आप इसे गुमनाम रखना चाहते हैं? (हाँ / नहीं)", "¿Quieres mantenerlo anónimo? (sí / no)",
     "Souhaitez-vous rester anonyme ? (oui / non)", "Möchtest du anonym bleiben? (ja / nein)",
     "हे अज्ञात ठेवायचे का? (होय / नाही)", "இதை பெயர் குறிப்பிடாமல் வைக்க விரும்புகிறீர்களா? (ஆம் / இல்லை)")
_add("ticket_confirm", "Want me to send this to HR? They'll handle it confidentially.",
     "क्या मैं इसे HR को भेज दूँ? वे इसे गोपनीय तरीके से संभालेंगे।", "¿Lo envío a RR. HH.? Lo tratarán de forma confidencial.",
     "Voulez-vous que je l'envoie aux RH ? Ils le traiteront de façon confidentielle.",
     "Soll ich das an HR schicken? Es wird vertraulich behandelt.",
     "हे HR ला पाठवू का? ते गोपनीयतेने हाताळतील.", "இதை HR-க்கு அனுப்பவா? அவர்கள் ரகசியமாகக் கையாள்வார்கள்.")
_add("ticket_done_anon", "Done - I've shared this with HR (reference #{ref}).\nThis will be handled confidentially, and they'll follow up.\nIf you want to add anything later, I'm here.",
     "हो गया - मैंने इसे HR के साथ साझा कर दिया है (संदर्भ #{ref})।\nइसे गोपनीय तरीके से संभाला जाएगा और वे आपसे संपर्क करेंगे।\nबाद में कुछ जोड़ना हो तो मैं यहीं हूँ।",
     "Listo: lo he compartido con RR. HH. (referencia #{ref}).\nSe tratará de forma confidencial y te contactarán.\nSi quieres añadir algo más tarde, aquí estoy.",
     "C'est fait : je l'ai transmis aux RH (référence #{ref}).\nCela sera traité de façon confidentielle et ils vous recontacteront.\nSi vous voulez ajouter quelque chose plus tard, je suis là.",
     "Erledigt: Ich habe das an HR weitergegeben (Referenz #{ref}).\nEs wird vertraulich behandelt und man meldet sich bei dir.\nWenn du später etwas ergänzen möchtest, bin ich da.",
     "झाले - मी हे HR ला कळवले आहे (संदर्भ #{ref}).\nहे गोपनीयतेने हाताळले जाईल आणि ते तुमच्याशी संपर्क साधतील.\nनंतर काही जोडायचे असल्यास मी इथे आहे.",
     "முடிந்தது - இதை HR-உடன் பகிர்ந்துள்ளேன் (குறிப்பு #{ref}).\nஇது ரகசியமாகக் கையாளப்படும்; அவர்கள் தொடர்பு கொள்வார்கள்.\nபின்னர் ஏதாவது சேர்க்க வேண்டுமானால் நான் இங்கே இருக்கிறேன்.")
_add("ticket_done", "Done - I've shared this with HR (reference #{ref}).\nThey'll review it and get back to you.\nIf anything else comes up, you can tell me anytime.",
     "हो गया - मैंने इसे HR के साथ साझा कर दिया है (संदर्भ #{ref})।\nवे इसकी समीक्षा करके आपसे संपर्क करेंगे।\nकुछ और हो तो मुझे कभी भी बताइए।",
     "Listo: lo he compartido con RR. HH. (referencia #{ref}).\nLo revisarán y te responderán.\nSi surge algo más, cuéntamelo cuando quieras.",
     "C'est fait : je l'ai transmis aux RH (référence #{ref}).\nIls l'examineront et reviendront vers vous.\nSi autre chose se présente, dites-le-moi à tout moment.",
     "Erledigt: Ich habe das an HR weitergegeben (Referenz #{ref}).\nSie prüfen es und melden sich bei dir.\nWenn noch etwas ist, sag es mir jederzeit.",
     "झाले - मी हे HR ला कळवले आहे (संदर्भ #{ref}).\nते तपासून तुमच्याशी संपर्क साधतील.\nआणखी काही असल्यास कधीही सांगा.",
     "முடிந்தது - இதை HR-உடன் பகிர்ந்துள்ளேன் (குறிப்பு #{ref}).\nஅவர்கள் பரிசீலித்து உங்களைத் தொடர்பு கொள்வார்கள்.\nவேறு ஏதாவது இருந்தால் எப்போது வேண்டுமானாலும் சொல்லுங்கள்.")
_add("ticket_dup", "It looks like you already have something similar open (#{ref}). I didn't create a duplicate. Want me to add a follow-up there?",
     "लगता है आपका एक ऐसा ही अनुरोध पहले से खुला है (#{ref})। मैंने डुप्लिकेट नहीं बनाया। क्या मैं वहाँ फ़ॉलो-अप जोड़ दूँ?",
     "Parece que ya tienes algo similar abierto (#{ref}). No he creado un duplicado. ¿Añado un seguimiento allí?",
     "Il semble que vous ayez déjà une demande similaire ouverte (#{ref}). Je n'ai pas créé de doublon. Voulez-vous que j'y ajoute un suivi ?",
     "Du hast offenbar schon etwas Ähnliches offen (#{ref}). Ich habe kein Duplikat angelegt. Soll ich dort eine Nachfrage ergänzen?",
     "तुमची अशीच एक विनंती आधीच उघडी आहे (#{ref}). मी डुप्लिकेट तयार केलेली नाही. तिथे पाठपुरावा जोडू का?",
     "இதே போன்ற ஒன்று ஏற்கனவே திறந்துள்ளது (#{ref}). நகல் உருவாக்கவில்லை. அங்கு தொடர் குறிப்பைச் சேர்க்கவா?")

# ---------------------------------------------------------------- appointment
_add("appt_topic", "Of course — what would you like to talk about? A one-line summary is plenty.",
     "बिल्कुल — आप किस बारे में बात करना चाहेंगे? एक पंक्ति का सार काफ़ी है।",
     "Por supuesto, ¿de qué quieres hablar? Con una línea basta.",
     "Bien sûr — de quoi souhaitez-vous parler ? Une phrase suffit.",
     "Natürlich — worüber möchtest du sprechen? Eine Zeile reicht.",
     "नक्कीच — कोणत्या विषयावर बोलायचे आहे? एका ओळीत सांगितले तरी पुरे.",
     "நிச்சயமாக — எதைப் பற்றி பேச விரும்புகிறீர்கள்? ஒரு வரி போதும்.")
_add("appt_date", "Which day works for you? (YYYY-MM-DD is easiest.)",
     "आपके लिए कौन सा दिन ठीक रहेगा? (YYYY-MM-DD सबसे आसान है।)", "¿Qué día te viene bien? (AAAA-MM-DD es lo más fácil.)",
     "Quel jour vous convient ? (AAAA-MM-JJ est le plus simple.)", "Welcher Tag passt dir? (JJJJ-MM-TT ist am einfachsten.)",
     "कोणता दिवस सोयीचा आहे? (YYYY-MM-DD सर्वात सोपे.)", "எந்த நாள் உங்களுக்கு ஏற்றது? (YYYY-MM-DD எளிதானது.)")
_add("appt_time", "What time suits you best? (e.g. 11:00 or 3pm)",
     "कौन सा समय आपके लिए सही रहेगा? (जैसे 11:00 या 3pm)", "¿A qué hora te viene mejor? (p. ej., 11:00 o 3pm)",
     "Quelle heure vous convient le mieux ? (p. ex. 11:00 ou 3pm)", "Welche Uhrzeit passt dir am besten? (z. B. 11:00 oder 3pm)",
     "कोणती वेळ सोयीची आहे? (उदा. 11:00 किंवा 3pm)", "எந்த நேரம் உங்களுக்கு ஏற்றது? (எ.கா. 11:00 அல்லது 3pm)")
_add("appt_mode", "Would you prefer this in person, over a call, or a video meeting?",
     "आप इसे आमने-सामने, फ़ोन कॉल पर, या वीडियो मीटिंग में करना पसंद करेंगे?",
     "¿Prefieres que sea en persona, por llamada o en videoconferencia?", "Préférez-vous en personne, par téléphone ou en visioconférence ?",
     "Möchtest du es persönlich, per Anruf oder als Videomeeting?", "हे प्रत्यक्ष भेटीत, फोनवर की व्हिडिओ मीटिंगमध्ये हवे?",
     "நேரில், அழைப்பில், அல்லது வீடியோ சந்திப்பில் — எது விருப்பம்?")
_add("appt_date_invalid", "That date looks like it's in the past. Which upcoming day works?",
     "यह तारीख बीत चुकी लगती है। कौन सा आगामी दिन ठीक रहेगा?", "Esa fecha parece ser del pasado. ¿Qué día próximo te viene bien?",
     "Cette date semble passée. Quel jour à venir vous convient ?", "Dieses Datum liegt in der Vergangenheit. Welcher kommende Tag passt?",
     "ही तारीख भूतकाळातील दिसते. पुढचा कोणता दिवस सोयीचा आहे?", "இந்தத் தேதி கடந்துவிட்டது. வரவிருக்கும் எந்த நாள் ஏற்றது?")
_add("appt_time_invalid", "I couldn't read that time — could you give it as 11:00 or 3pm?",
     "मैं यह समय समझ नहीं पाया — कृपया इसे 11:00 या 3pm के रूप में बताएँ।",
     "No pude leer esa hora; ¿puedes indicarla como 11:00 o 3pm?", "Je n'ai pas compris cette heure — pouvez-vous l'indiquer comme 11:00 ou 3pm ?",
     "Ich konnte die Uhrzeit nicht lesen — kannst du sie als 11:00 oder 3pm angeben?",
     "मला ती वेळ समजली नाही — कृपया 11:00 किंवा 3pm असे सांगा.", "அந்த நேரத்தைப் புரிந்துகொள்ள முடியவில்லை — 11:00 அல்லது 3pm என்று சொல்லுங்கள்.")

# ---------------------------------------------------------------- expense
_add("exp_type", "Sure — what kind of expense is it? (travel, meals, equipment, training, or something else)",
     "ज़रूर — यह किस तरह का खर्च है? (यात्रा, भोजन, उपकरण, प्रशिक्षण, या कुछ और)",
     "Claro, ¿qué tipo de gasto es? (viaje, comidas, equipo, formación u otro)",
     "Bien sûr — de quel type de dépense s'agit-il ? (voyage, repas, équipement, formation ou autre)",
     "Gern — um welche Art von Ausgabe handelt es sich? (Reise, Essen, Ausrüstung, Schulung oder etwas anderes)",
     "नक्कीच — हा कोणत्या प्रकारचा खर्च आहे? (प्रवास, जेवण, उपकरणे, प्रशिक्षण किंवा इतर)",
     "சரி — இது என்ன வகை செலவு? (பயணம், உணவு, உபகரணம், பயிற்சி அல்லது வேறு)")
_add("exp_amount", "How much was it? Just the number is fine.",
     "यह कितने का था? बस संख्या बताना काफ़ी है।", "¿Cuánto fue? Solo el número está bien.", "Combien cela a-t-il coûté ? Le chiffre seul suffit.",
     "Wie viel war es? Nur die Zahl genügt.", "किती खर्च झाला? फक्त संख्या सांगा.", "எவ்வளவு ஆனது? எண்ணை மட்டும் சொன்னால் போதும்.")
_add("exp_date", "What date was the expense? (YYYY-MM-DD works great.)",
     "खर्च किस तारीख को हुआ? (YYYY-MM-DD सबसे अच्छा रहेगा।)", "¿En qué fecha fue el gasto? (AAAA-MM-DD funciona muy bien.)",
     "À quelle date la dépense a-t-elle eu lieu ? (AAAA-MM-JJ convient très bien.)", "An welchem Datum fiel die Ausgabe an? (JJJJ-MM-TT passt gut.)",
     "खर्च कोणत्या तारखेला झाला? (YYYY-MM-DD सर्वोत्तम.)", "செலவு எந்தத் தேதியில்? (YYYY-MM-DD சிறந்தது.)")
_add("exp_desc", "Briefly, what was it for?", "संक्षेप में, यह किस लिए था?", "Brevemente, ¿para qué fue?", "En bref, à quoi cela correspondait-il ?",
     "Kurz gesagt: wofür war es?", "थोडक्यात, हे कशासाठी होते?", "சுருக்கமாக, இது எதற்காக?")
_add("exp_amount_invalid", "I couldn't read that amount — could you give me just the number, like 2500?",
     "मैं यह राशि समझ नहीं पाया — कृपया सिर्फ़ संख्या बताएँ, जैसे 2500।", "No pude leer ese importe; ¿puedes darme solo el número, como 2500?",
     "Je n'ai pas compris ce montant — pouvez-vous donner uniquement le chiffre, par exemple 2500 ?",
     "Ich konnte den Betrag nicht lesen — gib bitte nur die Zahl an, z. B. 2500.",
     "मला ती रक्कम समजली नाही — कृपया फक्त संख्या सांगा, उदा. 2500.", "அந்தத் தொகையைப் புரிந்துகொள்ள முடியவில்லை — 2500 போல எண்ணை மட்டும் சொல்லுங்கள்.")
_add("exp_date_invalid", "That date looks off. What date was the expense? (YYYY-MM-DD)",
     "यह तारीख सही नहीं लगती। खर्च किस तारीख को हुआ? (YYYY-MM-DD)", "Esa fecha no parece correcta. ¿En qué fecha fue el gasto? (AAAA-MM-DD)",
     "Cette date semble incorrecte. À quelle date la dépense a-t-elle eu lieu ? (AAAA-MM-JJ)",
     "Das Datum wirkt falsch. An welchem Datum fiel die Ausgabe an? (JJJJ-MM-TT)",
     "ही तारीख बरोबर वाटत नाही. खर्च कोणत्या तारखेला झाला? (YYYY-MM-DD)", "அந்தத் தேதி சரியாகத் தெரியவில்லை. செலவு எந்தத் தேதியில்? (YYYY-MM-DD)")

# ---------------------------------------------------------------- shift change
_add("shift_type", "Got it — is this to work from home, or to swap/change a shift?",
     "ठीक है — क्या यह घर से काम करने के लिए है, या शिफ़्ट बदलने/अदला-बदली के लिए?",
     "Entendido, ¿es para teletrabajar o para cambiar/intercambiar un turno?", "Compris — s'agit-il de télétravail ou d'un changement/échange d'horaire ?",
     "Verstanden — geht es um Homeoffice oder um einen Schichttausch/eine Schichtänderung?",
     "ठीक आहे — हे घरून काम करण्यासाठी आहे की शिफ्ट बदलण्यासाठी?", "சரி — இது வீட்டிலிருந்து வேலை செய்யவா, அல்லது ஷிப்ட் மாற்றவா?")
_add("shift_start", "Which day should this start? (YYYY-MM-DD works great.)",
     "यह किस दिन से शुरू होना चाहिए? (YYYY-MM-DD सबसे अच्छा रहेगा।)", "¿Qué día debería empezar? (AAAA-MM-DD funciona muy bien.)",
     "Quel jour cela doit-il commencer ? (AAAA-MM-JJ convient très bien.)", "An welchem Tag soll es beginnen? (JJJJ-MM-TT passt gut.)",
     "हे कोणत्या दिवसापासून सुरू व्हावे? (YYYY-MM-DD सर्वोत्तम.)", "இது எந்த நாளில் தொடங்க வேண்டும்? (YYYY-MM-DD சிறந்தது.)")
_add("shift_end", "And the last day? If it's just the one day, repeat the same date.",
     "और अंतिम दिन? अगर सिर्फ़ एक दिन है तो वही तारीख दोहराएँ।", "¿Y el último día? Si es solo un día, repite la misma fecha.",
     "Et le dernier jour ? Si ce n'est qu'un jour, répétez la même date.", "Und der letzte Tag? Bei nur einem Tag wiederhole dasselbe Datum.",
     "आणि शेवटचा दिवस? फक्त एकच दिवस असेल तर तीच तारीख पुन्हा द्या.", "கடைசி நாள்? ஒரே நாள் என்றால் அதே தேதியைச் சொல்லுங்கள்.")
_add("shift_reason", "What's the reason? A short line is enough.",
     "कारण क्या है? एक छोटी पंक्ति काफ़ी है।", "¿Cuál es el motivo? Una línea corta basta.", "Quel est le motif ? Une courte phrase suffit.",
     "Was ist der Grund? Eine kurze Zeile genügt.", "कारण काय आहे? एक छोटी ओळ पुरेशी आहे.", "காரணம் என்ன? ஒரு சிறிய வரி போதும்.")
_add("shift_max90", "Shift-change requests can't span more than 90 days. Could you shorten the range?",
     "शिफ़्ट-बदलाव के अनुरोध 90 दिनों से अधिक के नहीं हो सकते। क्या आप अवधि घटा सकते हैं?",
     "Las solicitudes de cambio de turno no pueden superar los 90 días. ¿Puedes acortar el rango?",
     "Les demandes de changement d'horaire ne peuvent pas dépasser 90 jours. Pouvez-vous raccourcir la période ?",
     "Schichtänderungen dürfen höchstens 90 Tage umfassen. Könntest du den Zeitraum verkürzen?",
     "शिफ्ट बदलाची विनंती 90 दिवसांपेक्षा जास्त असू शकत नाही. कालावधी कमी करता येईल का?",
     "ஷிப்ட் மாற்றக் கோரிக்கை 90 நாட்களுக்கு மேல் இருக்கக்கூடாது. காலத்தைக் குறைக்க முடியுமா?")

# ---------------------------------------------------------------- document
_add("doc_type", "Happy to help — which document do you need? (payslip, employment letter, experience letter, salary certificate, or a tax document like Form 16)",
     "ज़रूर मदद करूँगा — आपको कौन सा दस्तावेज़ चाहिए? (पेस्लिप, रोज़गार पत्र, अनुभव पत्र, वेतन प्रमाणपत्र, या Form 16 जैसा कर दस्तावेज़)",
     "Con gusto, ¿qué documento necesitas? (nómina, carta de empleo, carta de experiencia, certificado de salario o un documento fiscal como el Form 16)",
     "Avec plaisir — de quel document avez-vous besoin ? (fiche de paie, attestation de travail, certificat d'expérience, attestation de salaire ou document fiscal comme le Form 16)",
     "Gern — welches Dokument brauchst du? (Gehaltsabrechnung, Arbeitsbescheinigung, Arbeitszeugnis, Gehaltsbescheinigung oder ein Steuerdokument wie Form 16)",
     "आनंदाने मदत करेन — तुम्हाला कोणते कागदपत्र हवे? (पेस्लिप, नोकरीचे पत्र, अनुभव पत्र, पगार प्रमाणपत्र किंवा Form 16 सारखे कर दस्तऐवज)",
     "மகிழ்ச்சியுடன் உதவுகிறேன் — எந்த ஆவணம் தேவை? (சம்பளச் சீட்டு, வேலை கடிதம், அனுபவக் கடிதம், சம்பளச் சான்றிதழ், அல்லது Form 16 போன்ற வரி ஆவணம்)")
_add("doc_purpose", "What do you need it for? That helps HR issue the right version.",
     "आपको इसकी ज़रूरत किस लिए है? इससे HR सही संस्करण जारी कर पाएगा।", "¿Para qué lo necesitas? Así RR. HH. emitirá la versión correcta.",
     "À quoi doit-il servir ? Cela aide les RH à émettre la bonne version.", "Wofür brauchst du es? So kann HR die passende Version ausstellen.",
     "तुम्हाला हे कशासाठी हवे? त्यामुळे HR योग्य आवृत्ती देऊ शकेल.", "இது எதற்குத் தேவை? அதனால் HR சரியான பதிப்பை வழங்க முடியும்.")

# ---------------------------------------------------------------- request completions
_add("done_appt", "Booked — HR will confirm the slot with you shortly. 📅",
     "बुक हो गया — HR जल्द ही आपके साथ समय की पुष्टि करेगा। 📅", "Reservado: RR. HH. te confirmará el horario en breve. 📅",
     "Réservé — les RH vous confirmeront le créneau sous peu. 📅", "Gebucht — HR bestätigt dir den Termin in Kürze. 📅",
     "बुक झाले — HR लवकरच वेळ निश्चित करेल. 📅", "பதிவு செய்யப்பட்டது — HR விரைவில் நேரத்தை உறுதிப்படுத்தும். 📅")
_add("done_expense", "Submitted — Finance will pick it up from here. 🧾",
     "जमा हो गया — अब आगे Finance इसे देखेगा। 🧾", "Enviado: Finanzas se encargará a partir de aquí. 🧾",
     "Envoyé — la Finance prend le relais. 🧾", "Eingereicht — ab hier übernimmt die Finanzabteilung. 🧾",
     "सादर झाले — पुढे Finance हे पाहील. 🧾", "சமர்ப்பிக்கப்பட்டது — இனி Finance பார்த்துக்கொள்ளும். 🧾")
_add("done_shift", "Sent — your manager will review it and HR has a copy. 🔄",
     "भेज दिया — आपके मैनेजर इसकी समीक्षा करेंगे और HR के पास भी प्रति है। 🔄",
     "Enviado: tu responsable lo revisará y RR. HH. tiene una copia. 🔄", "Envoyé — votre manager l'examinera et les RH en ont une copie. 🔄",
     "Gesendet — deine Führungskraft prüft es und HR hat eine Kopie. 🔄", "पाठवले — तुमचे व्यवस्थापक पाहतील आणि HR कडे प्रत आहे. 🔄",
     "அனுப்பப்பட்டது — உங்கள் மேலாளர் பரிசீலிப்பார்; HR-க்கும் நகல் உள்ளது. 🔄")
_add("done_document", "Requested — HR will send it across once it's ready. 📄",
     "अनुरोध भेज दिया — तैयार होते ही HR इसे भेज देगा। 📄", "Solicitado: RR. HH. te lo enviará en cuanto esté listo. 📄",
     "Demandé — les RH vous l'enverront dès qu'il sera prêt. 📄", "Angefragt — HR schickt es dir, sobald es fertig ist. 📄",
     "विनंती केली — तयार झाल्यावर HR ते पाठवेल. 📄", "கோரப்பட்டது — தயாரானதும் HR அனுப்பும். 📄")
_add("req_save_fail", "Something went wrong saving that request. Please try again.",
     "वह अनुरोध सहेजते समय कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें।", "Algo salió mal al guardar esa solicitud. Inténtalo de nuevo.",
     "Un problème est survenu lors de l'enregistrement. Veuillez réessayer.", "Beim Speichern der Anfrage ist etwas schiefgelaufen. Bitte versuche es erneut.",
     "ती विनंती जतन करताना काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.", "அந்தக் கோரிக்கையைச் சேமிக்கும்போது பிழை ஏற்பட்டது. மீண்டும் முயற்சிக்கவும்.")
_add("req_missing", "Almost there — I still need a couple of details before I can submit this.",
     "लगभग हो गया — जमा करने से पहले मुझे कुछ और जानकारी चाहिए।", "Casi listo: aún necesito un par de datos antes de enviarlo.",
     "Presque terminé — il me manque encore quelques détails avant d'envoyer.", "Fast geschafft — ich brauche noch ein paar Angaben, bevor ich das absenden kann.",
     "जवळपास झाले — सादर करण्यापूर्वी आणखी काही तपशील हवेत.", "கிட்டத்தட்ட முடிந்தது — சமர்ப்பிக்கும் முன் இன்னும் சில விவரங்கள் தேவை.")
_add("req_generic_fail", "Something went wrong on my side. Could you try that again?",
     "मेरी तरफ़ से कुछ गड़बड़ हो गई। क्या आप फिर से कोशिश कर सकते हैं?", "Algo salió mal por mi parte. ¿Puedes intentarlo de nuevo?",
     "Un problème est survenu de mon côté. Pouvez-vous réessayer ?", "Bei mir ist etwas schiefgelaufen. Kannst du es noch einmal versuchen?",
     "माझ्याकडून काहीतरी चुकले. कृपया पुन्हा प्रयत्न कराल का?", "என் பக்கத்தில் பிழை ஏற்பட்டது. மீண்டும் முயற்சிக்க முடியுமா?")

# ---------------------------------------------------------------- confirm pieces
_add("say_yes", "Say yes to confirm or no to make changes.",
     "पुष्टि के लिए 'हाँ' कहें या बदलाव के लिए 'नहीं' कहें।", "Di sí para confirmar o no para hacer cambios.",
     "Dites oui pour confirmer ou non pour modifier.", "Sag Ja zum Bestätigen oder Nein, um etwas zu ändern.",
     "पुष्टीसाठी 'होय' म्हणा किंवा बदलांसाठी 'नाही' म्हणा.", "உறுதிப்படுத்த 'ஆம்' என்றும், மாற்ற 'இல்லை' என்றும் சொல்லுங்கள்.")
HEADERS = {
    "Want me to submit this leave request?": ("conf_leave", {
        "hi": "क्या मैं यह छुट्टी का अनुरोध जमा कर दूँ?", "es": "¿Envío esta solicitud de permiso?",
        "fr": "Voulez-vous que j'envoie cette demande de congé ?", "de": "Soll ich diesen Antrag einreichen?",
        "mr": "ही रजेची विनंती सादर करू का?", "ta": "இந்த விடுப்பு கோரிக்கையைச் சமர்ப்பிக்கவா?"}),
    "Ready to send this to HR?": ("conf_ticket", {
        "hi": "क्या इसे HR को भेजने के लिए तैयार हूँ?", "es": "¿Listo para enviarlo a RR. HH.?",
        "fr": "Prêt à l'envoyer aux RH ?", "de": "Bereit, das an HR zu senden?",
        "mr": "हे HR ला पाठवण्यास तयार आहे का?", "ta": "இதை HR-க்கு அனுப்பத் தயாரா?"}),
    "Want me to send this to HR?": ("conf_appt", {
        "hi": "क्या मैं इसे HR को भेज दूँ?", "es": "¿Lo envío a RR. HH.?", "fr": "Voulez-vous que je l'envoie aux RH ?",
        "de": "Soll ich das an HR senden?", "mr": "हे HR ला पाठवू का?", "ta": "இதை HR-க்கு அனுப்பவா?"}),
    "Want me to submit this claim?": ("conf_expense", {
        "hi": "क्या मैं यह दावा जमा कर दूँ?", "es": "¿Envío esta solicitud de reembolso?",
        "fr": "Voulez-vous que j'envoie cette demande de remboursement ?", "de": "Soll ich diese Abrechnung einreichen?",
        "mr": "हा दावा सादर करू का?", "ta": "இந்தக் கோரிக்கையைச் சமர்ப்பிக்கவா?"}),
    "Want me to send this to your manager and HR?": ("conf_shift", {
        "hi": "क्या मैं इसे आपके मैनेजर और HR को भेज दूँ?", "es": "¿Lo envío a tu responsable y a RR. HH.?",
        "fr": "Voulez-vous que je l'envoie à votre manager et aux RH ?", "de": "Soll ich das an deine Führungskraft und HR senden?",
        "mr": "हे तुमच्या व्यवस्थापकाला आणि HR ला पाठवू का?", "ta": "இதை உங்கள் மேலாளர் மற்றும் HR-க்கு அனுப்பவா?"}),
    "Want me to request this from HR?": ("conf_doc", {
        "hi": "क्या मैं यह HR से मँगवा दूँ?", "es": "¿Lo solicito a RR. HH.?", "fr": "Voulez-vous que je le demande aux RH ?",
        "de": "Soll ich das bei HR anfordern?", "mr": "हे HR कडून मागवू का?", "ta": "இதை HR-இடம் கோரவா?"}),
    "Ready to submit this?": ("conf_generic", {
        "hi": "क्या इसे जमा करने के लिए तैयार हूँ?", "es": "¿Listo para enviar esto?", "fr": "Prêt à envoyer ceci ?",
        "de": "Bereit zum Absenden?", "mr": "हे सादर करण्यास तयार आहे का?", "ta": "இதைச் சமர்ப்பிக்கத் தயாரா?"}),
}
LABELS = {
    "About": {"hi": "विषय", "es": "Asunto", "fr": "Sujet", "de": "Thema", "mr": "विषय", "ta": "பொருள்"},
    "Date": {"hi": "तारीख", "es": "Fecha", "fr": "Date", "de": "Datum", "mr": "तारीख", "ta": "தேதி"},
    "Time": {"hi": "समय", "es": "Hora", "fr": "Heure", "de": "Uhrzeit", "mr": "वेळ", "ta": "நேரம்"},
    "Mode": {"hi": "तरीका", "es": "Modalidad", "fr": "Mode", "de": "Art", "mr": "पद्धत", "ta": "முறை"},
    "Type": {"hi": "प्रकार", "es": "Tipo", "fr": "Type", "de": "Art", "mr": "प्रकार", "ta": "வகை"},
    "Amount": {"hi": "राशि", "es": "Importe", "fr": "Montant", "de": "Betrag", "mr": "रक्कम", "ta": "தொகை"},
    "For": {"hi": "किसलिए", "es": "Para", "fr": "Pour", "de": "Wofür", "mr": "कशासाठी", "ta": "எதற்காக"},
    "Request": {"hi": "अनुरोध", "es": "Solicitud", "fr": "Demande", "de": "Anfrage", "mr": "विनंती", "ta": "கோரிக்கை"},
    "From": {"hi": "से", "es": "Desde", "fr": "Du", "de": "Von", "mr": "पासून", "ta": "முதல்"},
    "To": {"hi": "तक", "es": "Hasta", "fr": "Au", "de": "Bis", "mr": "पर्यंत", "ta": "வரை"},
    "Reason": {"hi": "कारण", "es": "Motivo", "fr": "Motif", "de": "Grund", "mr": "कारण", "ta": "காரணம்"},
    "Document": {"hi": "दस्तावेज़", "es": "Documento", "fr": "Document", "de": "Dokument", "mr": "कागदपत्र", "ta": "ஆவணம்"},
    "Purpose": {"hi": "उद्देश्य", "es": "Finalidad", "fr": "Objet", "de": "Zweck", "mr": "उद्देश", "ta": "நோக்கம்"},
    "Issue": {"hi": "समस्या", "es": "Asunto", "fr": "Problème", "de": "Anliegen", "mr": "समस्या", "ta": "பிரச்சினை"},
    "Department": {"hi": "विभाग", "es": "Departamento", "fr": "Service", "de": "Abteilung", "mr": "विभाग", "ta": "துறை"},
    "Anonymous": {"hi": "गुमनाम", "es": "Anónimo", "fr": "Anonyme", "de": "Anonym", "mr": "अज्ञात", "ta": "பெயரற்றது"},
    "Not anonymous": {"hi": "गुमनाम नहीं", "es": "No anónimo", "fr": "Non anonyme", "de": "Nicht anonym", "mr": "अज्ञात नाही", "ta": "பெயருடன்"},
}
_FROM_TO = {"hi": "{a} से {b} तक", "es": "Del {a} al {b}", "fr": "Du {a} au {b}", "de": "Vom {a} bis {b}",
            "mr": "{a} ते {b}", "ta": "{a} முதல் {b} வரை"}

# ---------------------------------------------------------------- misc fixed replies
_add("cancelled", "Okay, I've cancelled that {flow}. Nothing was submitted. What else can I help with?",
     "ठीक है, मैंने वह {flow} रद्द कर दिया। कुछ भी जमा नहीं हुआ। और किसमें मदद करूँ?",
     "De acuerdo, he cancelado: {flow}. No se envió nada. ¿En qué más puedo ayudarte?",
     "D'accord, j'ai annulé : {flow}. Rien n'a été envoyé. Que puis-je faire d'autre pour vous ?",
     "Okay, ich habe das abgebrochen ({flow}). Es wurde nichts eingereicht. Wobei kann ich sonst helfen?",
     "ठीक आहे, मी ते रद्द केले ({flow}). काहीही सादर झाले नाही. आणखी कशात मदत करू?",
     "சரி, அதை ரத்து செய்தேன் ({flow}). எதுவும் சமர்ப்பிக்கப்படவில்லை. வேறு எப்படி உதவலாம்?")
FLOW_LABELS = {
    "leave request": {"hi": "छुट्टी का अनुरोध", "es": "solicitud de permiso", "fr": "demande de congé", "de": "Urlaubsantrag", "mr": "रजेची विनंती", "ta": "விடுப்பு கோரிக்கை"},
    "ticket": {"hi": "टिकट", "es": "ticket", "fr": "ticket", "de": "Ticket", "mr": "तिकीट", "ta": "டிக்கெட்"},
    "appointment request": {"hi": "अपॉइंटमेंट अनुरोध", "es": "solicitud de cita", "fr": "demande de rendez-vous", "de": "Terminanfrage", "mr": "भेटीची विनंती", "ta": "சந்திப்பு கோரிக்கை"},
    "expense claim": {"hi": "खर्च दावा", "es": "solicitud de reembolso", "fr": "note de frais", "de": "Spesenabrechnung", "mr": "खर्चाचा दावा", "ta": "செலவு கோரிக்கை"},
    "shift change request": {"hi": "शिफ़्ट बदलाव अनुरोध", "es": "cambio de turno", "fr": "changement d'horaire", "de": "Schichtänderung", "mr": "शिफ्ट बदल विनंती", "ta": "ஷிப்ட் மாற்றக் கோரிக்கை"},
    "document request": {"hi": "दस्तावेज़ अनुरोध", "es": "solicitud de documento", "fr": "demande de document", "de": "Dokumentanfrage", "mr": "कागदपत्र विनंती", "ta": "ஆவணக் கோரிக்கை"},
    "policy query": {"hi": "नीति संबंधी प्रश्न", "es": "consulta de política", "fr": "question de politique", "de": "Richtlinienfrage", "mr": "धोरणविषयक प्रश्न", "ta": "கொள்கை கேள்வி"},
}
_add("switch", "Got it, switching gears from {a} to {b}.",
     "ठीक है, {a} से {b} पर चलते हैं।", "Entendido, cambiamos de {a} a {b}.", "Compris, on passe de {a} à {b}.",
     "Verstanden, wir wechseln von {a} zu {b}.", "ठीक आहे, {a} वरून {b} कडे वळूया.", "சரி, {a} இலிருந்து {b} க்கு மாறுகிறோம்.")
_add("empty", "I missed that message. Could you send it one more time?",
     "मुझसे वह संदेश छूट गया। क्या आप उसे एक बार फिर भेज सकते हैं?", "No recibí ese mensaje. ¿Puedes enviarlo una vez más?",
     "Je n'ai pas reçu ce message. Pouvez-vous le renvoyer ?", "Die Nachricht ist bei mir nicht angekommen. Kannst du sie noch einmal senden?",
     "तो संदेश माझ्याकडून चुकला. कृपया पुन्हा पाठवाल का?", "அந்தச் செய்தி எனக்குக் கிடைக்கவில்லை. மீண்டும் அனுப்ப முடியுமா?")
_add("help_more", "What can I help you with?", "मैं आपकी किस बारे में मदद कर सकता हूँ?", "¿En qué puedo ayudarte?",
     "En quoi puis-je vous aider ?", "Wobei kann ich dir helfen?", "मी तुम्हाला कशात मदत करू?", "நான் உங்களுக்கு எப்படி உதவலாம்?")
_add("no_change_later", "No problem. If you change your mind, just ask me again.",
     "कोई बात नहीं। अगर आप बदलना चाहें तो बस फिर से पूछ लीजिए।", "Sin problema. Si cambias de opinión, solo pídemelo de nuevo.",
     "Pas de souci. Si vous changez d'avis, redemandez-moi simplement.", "Kein Problem. Falls du es dir anders überlegst, frag mich einfach noch einmal.",
     "हरकत नाही. मत बदलले तर फक्त पुन्हा विचारा.", "பரவாயில்லை. மனம் மாறினால் மீண்டும் கேளுங்கள்.")
_add("no_change_submit", "No problem — tell me what you'd like to change, or say when you're ready to submit.",
     "कोई बात नहीं — बताइए क्या बदलना है, या तैयार होने पर कहिए कि जमा कर दूँ।",
     "Sin problema: dime qué quieres cambiar o avísame cuando quieras enviarlo.",
     "Pas de souci — dites-moi ce que vous voulez modifier, ou dites quand vous êtes prêt à envoyer.",
     "Kein Problem — sag mir, was du ändern möchtest, oder Bescheid, wenn ich einreichen soll.",
     "हरकत नाही — काय बदलायचे ते सांगा किंवा सादर करण्यास तयार असाल तेव्हा सांगा.",
     "பரவாயில்லை — எதை மாற்ற வேண்டும் என்று சொல்லுங்கள், அல்லது சமர்ப்பிக்கத் தயாரானதும் சொல்லுங்கள்.")
_add("no_change_send", "No problem — tell me what to change, or say when you're ready to send it.",
     "कोई बात नहीं — बताइए क्या बदलना है, या तैयार होने पर कहिए कि भेज दूँ।",
     "Sin problema: dime qué cambiar o avísame cuando quieras enviarlo.", "Pas de souci — dites-moi quoi modifier, ou dites quand vous êtes prêt à envoyer.",
     "Kein Problem — sag mir, was ich ändern soll, oder Bescheid, wenn ich es senden soll.",
     "हरकत नाही — काय बदलायचे ते सांगा किंवा पाठवण्यास तयार असाल तेव्हा सांगा.", "பரவாயில்லை — எதை மாற்ற வேண்டும் என்று சொல்லுங்கள், அல்லது அனுப்பத் தயாரானதும் சொல்லுங்கள்.")
_add("fallback_here", "I am here with you. What do you need right now?",
     "मैं आपके साथ हूँ। अभी आपको किस चीज़ की ज़रूरत है?", "Estoy aquí contigo. ¿Qué necesitas ahora mismo?",
     "Je suis là avec vous. De quoi avez-vous besoin maintenant ?", "Ich bin für dich da. Was brauchst du gerade?",
     "मी तुमच्यासोबत आहे. आत्ता तुम्हाला काय हवे आहे?", "நான் உங்களுடன் இருக்கிறேன். இப்போது உங்களுக்கு என்ன தேவை?")
_add("emotional", "That sounds really tough. I'm here with you. Want me to help you structure what to say, or should I raise this with HR?",
     "यह सच में कठिन लगता है। मैं आपके साथ हूँ। क्या मैं आपको अपनी बात रखने में मदद करूँ, या इसे HR के सामने उठाऊँ?",
     "Suena realmente difícil. Estoy aquí contigo. ¿Quieres que te ayude a estructurar lo que vas a decir, o lo planteo a RR. HH.?",
     "Cela semble vraiment difficile. Je suis là avec vous. Voulez-vous que je vous aide à structurer ce que vous direz, ou que j'en parle aux RH ?",
     "Das klingt wirklich schwer. Ich bin für dich da. Soll ich dir helfen, deine Worte zu ordnen, oder soll ich das bei HR ansprechen?",
     "हे खरोखर कठीण वाटते. मी तुमच्यासोबत आहे. काय बोलायचे ते मांडायला मदत करू का, की HR कडे मांडू?",
     "இது மிகவும் கடினமாகத் தெரிகிறது. நான் உங்களுடன் இருக்கிறேன். என்ன சொல்வது என்பதை ஒழுங்கமைக்க உதவவா, அல்லது HR-இடம் எடுத்துச் செல்லவா?")
_add("resign", "I am really glad you said this here — that is a big thing to carry. If you are set on moving on, HR can walk you through notice, handover, and benefits smoothly. If something at work is pushing you to this, we can also help you talk it through or escalate safely. What feels most useful right now: **steps to resign**, or **talking about what is going on** before you decide?",
     "आपने यह यहाँ कहा, यह अच्छा लगा — यह उठाने में भारी बात है। अगर आप आगे बढ़ने का मन बना चुके हैं, तो HR नोटिस, हैंडओवर और लाभों में आपकी आसानी से मदद कर सकता है। अगर काम की कोई बात आपको इस ओर धकेल रही है, तो हम उस पर बात करने या सुरक्षित तरीके से आगे उठाने में भी मदद कर सकते हैं। अभी आपको क्या ज़्यादा काम का लगेगा: **इस्तीफ़ा देने के चरण**, या फ़ैसले से पहले **जो हो रहा है उस पर बात करना**?",
     "Me alegra mucho que lo hayas dicho aquí; es algo muy pesado de llevar. Si ya has decidido irte, RR. HH. puede guiarte con el preaviso, el traspaso y los beneficios. Si algo del trabajo te empuja a esto, también podemos ayudarte a hablarlo o a escalarlo de forma segura. ¿Qué te sería más útil ahora: **los pasos para renunciar**, o **hablar de lo que está pasando** antes de decidir?",
     "Je suis vraiment content que vous l'ayez dit ici — c'est lourd à porter. Si vous êtes décidé à partir, les RH peuvent vous accompagner pour le préavis, la passation et les avantages. Si quelque chose au travail vous y pousse, nous pouvons aussi en parler ou le remonter en toute sécurité. Qu'est-ce qui vous aiderait le plus : **les étapes pour démissionner**, ou **parler de ce qui se passe** avant de décider ?",
     "Ich bin wirklich froh, dass du das hier sagst — das ist eine schwere Last. Wenn du dich zum Gehen entschieden hast, begleitet dich HR durch Kündigungsfrist, Übergabe und Leistungen. Wenn dich etwas bei der Arbeit dazu drängt, können wir auch darüber sprechen oder es sicher eskalieren. Was hilft dir jetzt mehr: **die Schritte zur Kündigung** oder **darüber sprechen, was los ist**, bevor du dich entscheidest?",
     "तुम्ही हे इथे सांगितलेत याचा मला आनंद आहे — हे खूप मोठे ओझे आहे. तुम्ही पुढे जाण्याचे ठरवले असेल तर HR नोटीस, हस्तांतरण आणि लाभ यात सहज मार्गदर्शन करू शकते. कामावरील काही गोष्टी तुम्हाला या दिशेने ढकलत असतील तर त्यावर बोलायला किंवा सुरक्षितपणे पुढे मांडायला आम्ही मदत करू शकतो. आत्ता काय जास्त उपयुक्त वाटते: **राजीनामा देण्याच्या पायऱ्या**, की निर्णयापूर्वी **काय चालले आहे त्याबद्दल बोलणे**?",
     "நீங்கள் இதை இங்கே சொன்னது மகிழ்ச்சி — இது சுமக்க கடினமான விஷயம். நீங்கள் விலக முடிவு செய்திருந்தால், அறிவிப்புக் காலம், ஒப்படைப்பு, சலுகைகள் குறித்து HR வழிகாட்டும். வேலையில் ஏதோ ஒன்று உங்களை இப்படித் தள்ளினால், அதைப் பற்றிப் பேசவும் பாதுகாப்பாக எடுத்துச் செல்லவும் உதவ முடியும். இப்போது எது பயனுள்ளது: **ராஜினாமா செய்யும் படிகள்**, அல்லது முடிவெடுக்கும் முன் **என்ன நடக்கிறது என்பதைப் பற்றிப் பேசுவது**?")
_add("help_default", "Got it — do you want to complete a task, fix an issue, or ask a policy question?",
     "ठीक है — क्या आप कोई काम पूरा करना चाहते हैं, किसी समस्या को ठीक करना चाहते हैं, या नीति से जुड़ा सवाल पूछना चाहते हैं?",
     "Entendido: ¿quieres completar una tarea, resolver un problema o hacer una pregunta sobre políticas?",
     "Compris — souhaitez-vous effectuer une tâche, résoudre un problème ou poser une question sur la politique ?",
     "Verstanden — möchtest du etwas erledigen, ein Problem lösen oder eine Richtlinienfrage stellen?",
     "ठीक आहे — तुम्हाला एखादे काम पूर्ण करायचे आहे, समस्या सोडवायची आहे की धोरणाबद्दल प्रश्न विचारायचा आहे?",
     "சரி — ஒரு பணியை முடிக்க, ஒரு பிரச்சினையைத் தீர்க்க, அல்லது கொள்கை பற்றி கேட்க விரும்புகிறீர்களா?")

# escalate / hand-off
_add("esc_none", "I don't see an open ticket to escalate. If you have a new issue, I can help you raise a ticket.",
     "मुझे बढ़ाने के लिए कोई खुला टिकट नहीं दिखा। अगर कोई नई समस्या है तो मैं टिकट बनाने में मदद कर सकता हूँ।",
     "No veo ningún ticket abierto para escalar. Si tienes un problema nuevo, puedo ayudarte a crear uno.",
     "Je ne vois aucun ticket ouvert à escalader. Si vous avez un nouveau problème, je peux vous aider à en créer un.",
     "Ich sehe kein offenes Ticket zum Eskalieren. Bei einem neuen Anliegen helfe ich dir, ein Ticket anzulegen.",
     "वाढवण्यासाठी कोणतेही उघडे तिकीट दिसत नाही. नवीन समस्या असल्यास तिकीट तयार करायला मदत करू शकतो.",
     "உயர்த்த திறந்த டிக்கெட் எதுவும் இல்லை. புதிய பிரச்சினை இருந்தால் டிக்கெட் உருவாக்க உதவுவேன்.")
_add("esc_done", "Done. I've escalated your ticket #{ref} to critical priority and flagged it for immediate attention.",
     "हो गया। मैंने आपका टिकट #{ref} अत्यंत प्राथमिकता पर बढ़ा दिया है और तुरंत ध्यान के लिए चिह्नित कर दिया है।",
     "Listo. He escalado tu ticket #{ref} a prioridad crítica y lo he marcado para atención inmediata.",
     "C'est fait. J'ai escaladé votre ticket #{ref} en priorité critique et l'ai signalé pour une prise en charge immédiate.",
     "Erledigt. Ich habe dein Ticket #{ref} auf kritische Priorität eskaliert und für sofortige Bearbeitung markiert.",
     "झाले. मी तुमचे तिकीट #{ref} अत्यंत प्राधान्यावर वाढवले आणि तातडीच्या लक्षासाठी चिन्हांकित केले.",
     "முடிந்தது. உங்கள் டிக்கெட் #{ref} ஐ முக்கிய முன்னுரிமைக்கு உயர்த்தி உடனடி கவனத்திற்குக் குறித்துள்ளேன்.")
_add("esc_fail", "Something went wrong while escalating. Please try again.",
     "बढ़ाते समय कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें।", "Algo salió mal al escalar. Inténtalo de nuevo.",
     "Un problème est survenu lors de l'escalade. Veuillez réessayer.", "Beim Eskalieren ist etwas schiefgelaufen. Bitte versuche es erneut.",
     "वाढवताना काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.", "உயர்த்தும்போது பிழை ஏற்பட்டது. மீண்டும் முயற்சிக்கவும்.")
_add("ho_fail", "I couldn't raise that with {owner} just now. Please try again in a moment.",
     "मैं अभी इसे {owner} के पास नहीं उठा पाया। कृपया थोड़ी देर में फिर कोशिश करें।", "No pude plantearlo a {owner} ahora mismo. Inténtalo de nuevo en un momento.",
     "Je n'ai pas pu le transmettre à {owner} à l'instant. Veuillez réessayer dans un moment.", "Ich konnte das gerade nicht an {owner} weitergeben. Bitte versuche es gleich noch einmal.",
     "मी आत्ता हे {owner} कडे मांडू शकलो नाही. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.", "இப்போது {owner} இடம் எடுத்துச் செல்ல முடியவில்லை. சிறிது நேரம் கழித்து முயற்சிக்கவும்.")
_add("ho_dup", "You already have a similar request open with {owner} (#{ref}), so I haven't created a duplicate.",
     "{owner} के पास आपका ऐसा ही अनुरोध पहले से खुला है (#{ref}), इसलिए मैंने डुप्लिकेट नहीं बनाया।",
     "Ya tienes una solicitud similar abierta con {owner} (#{ref}), así que no he creado un duplicado.",
     "Vous avez déjà une demande similaire ouverte auprès de {owner} (#{ref}), je n'ai donc pas créé de doublon.",
     "Du hast bereits eine ähnliche Anfrage bei {owner} offen (#{ref}), daher habe ich kein Duplikat angelegt.",
     "{owner} कडे तुमची अशीच विनंती आधीच उघडी आहे (#{ref}), म्हणून मी डुप्लिकेट तयार केली नाही.",
     "{owner} இடம் இதே போன்ற கோரிக்கை ஏற்கனவே திறந்துள்ளது (#{ref}); நகல் உருவாக்கவில்லை.")
_add("ho_it", "Done. I've raised an IT ticket and the helpdesk will follow up (reference #{ref}).",
     "हो गया। मैंने IT टिकट बना दिया है और हेल्पडेस्क आपसे संपर्क करेगा (संदर्भ #{ref})।",
     "Listo. He creado un ticket de TI y el servicio de soporte te contactará (referencia #{ref}).",
     "C'est fait. J'ai créé un ticket informatique et le support vous recontactera (référence #{ref}).",
     "Erledigt. Ich habe ein IT-Ticket angelegt und der Helpdesk meldet sich (Referenz #{ref}).",
     "झाले. मी IT तिकीट तयार केले आहे आणि हेल्पडेस्क संपर्क साधेल (संदर्भ #{ref}).",
     "முடிந்தது. IT டிக்கெட் உருவாக்கியுள்ளேன்; ஹெல்ப்டெஸ்க் தொடர்பு கொள்ளும் (குறிப்பு #{ref}).")
_add("ho_hr", "Done. I've asked HR and they'll reply with the official answer (reference #{ref}).",
     "हो गया। मैंने HR से पूछ लिया है और वे आधिकारिक उत्तर देंगे (संदर्भ #{ref})।",
     "Listo. He consultado a RR. HH. y te responderán con la respuesta oficial (referencia #{ref}).",
     "C'est fait. J'ai posé la question aux RH et ils vous répondront officiellement (référence #{ref}).",
     "Erledigt. Ich habe HR gefragt und du bekommst die offizielle Antwort (Referenz #{ref}).",
     "झाले. मी HR ला विचारले आहे आणि ते अधिकृत उत्तर देतील (संदर्भ #{ref}).",
     "முடிந்தது. HR-இடம் கேட்டுள்ளேன்; அவர்கள் அதிகாரப்பூர்வ பதிலை அளிப்பார்கள் (குறிப்பு #{ref}).")

# policy / model availability
_add("policy_off", "Policy search is switched off right now, so I can't look that up. I can raise the question with HR so you get the official answer. Would you like me to?",
     "नीति खोज अभी बंद है, इसलिए मैं यह नहीं देख सकता। मैं यह प्रश्न HR के सामने रख सकता हूँ ताकि आपको आधिकारिक उत्तर मिले। क्या मैं ऐसा करूँ?",
     "La búsqueda de políticas está desactivada ahora, así que no puedo consultarlo. Puedo plantear la pregunta a RR. HH. para que tengas la respuesta oficial. ¿Quieres que lo haga?",
     "La recherche de politiques est désactivée pour le moment, je ne peux donc pas consulter cela. Je peux poser la question aux RH pour que vous ayez la réponse officielle. Voulez-vous que je le fasse ?",
     "Die Richtliniensuche ist derzeit deaktiviert, daher kann ich das nicht nachschlagen. Ich kann die Frage an HR weitergeben, damit du die offizielle Antwort erhältst. Soll ich das tun?",
     "धोरण शोध सध्या बंद आहे, त्यामुळे मी ते पाहू शकत नाही. अधिकृत उत्तरासाठी मी हा प्रश्न HR ला विचारू शकतो. करू का?",
     "கொள்கைத் தேடல் இப்போது முடக்கப்பட்டுள்ளது, எனவே பார்க்க முடியாது. அதிகாரப்பூர்வ பதிலுக்காக HR-இடம் கேட்கலாம். கேட்கவா?")
_add("policy_err", "I can't search the policy documents right now. Please try again in a moment, or I can raise the question with HR. Would you like me to?",
     "मैं अभी नीति दस्तावेज़ों में खोज नहीं कर पा रहा। कृपया थोड़ी देर में फिर कोशिश करें, या मैं प्रश्न HR के सामने रख सकता हूँ। क्या मैं ऐसा करूँ?",
     "Ahora no puedo buscar en los documentos de políticas. Inténtalo de nuevo en un momento, o puedo plantear la pregunta a RR. HH. ¿Quieres que lo haga?",
     "Je ne peux pas consulter les documents de politique pour le moment. Réessayez dans un instant, ou je peux poser la question aux RH. Voulez-vous que je le fasse ?",
     "Ich kann die Richtliniendokumente gerade nicht durchsuchen. Versuche es gleich noch einmal, oder ich gebe die Frage an HR weiter. Soll ich das tun?",
     "मी आत्ता धोरण कागदपत्रांमध्ये शोधू शकत नाही. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा, किंवा मी HR ला प्रश्न विचारू शकतो. करू का?",
     "இப்போது கொள்கை ஆவணங்களில் தேட முடியவில்லை. சிறிது நேரம் கழித்து முயற்சிக்கவும், அல்லது HR-இடம் கேட்கலாம். கேட்கவா?")
_add("rag_no_match", "I couldn't find this in the policy documents I have access to, and I don't want to guess at company policy. I can raise a question with HR so you get the official answer. Would you like me to do that?",
     "मुझे यह अपने पास उपलब्ध नीति दस्तावेज़ों में नहीं मिला, और मैं कंपनी की नीति के बारे में अंदाज़ा नहीं लगाना चाहता। मैं HR के सामने प्रश्न रख सकता हूँ ताकि आपको आधिकारिक उत्तर मिले। क्या मैं ऐसा करूँ?",
     "No encontré esto en los documentos de políticas a los que tengo acceso y no quiero adivinar la política de la empresa. Puedo plantear la pregunta a RR. HH. para que tengas la respuesta oficial. ¿Quieres que lo haga?",
     "Je n'ai pas trouvé cela dans les documents de politique auxquels j'ai accès et je ne veux pas deviner la politique de l'entreprise. Je peux poser la question aux RH pour que vous ayez la réponse officielle. Voulez-vous que je le fasse ?",
     "Ich habe das in den Richtliniendokumenten, auf die ich Zugriff habe, nicht gefunden und möchte die Unternehmensrichtlinie nicht erraten. Ich kann eine Frage an HR stellen, damit du die offizielle Antwort bekommst. Soll ich das tun?",
     "मला हे माझ्याकडील धोरण कागदपत्रांमध्ये सापडले नाही आणि कंपनीच्या धोरणाचा अंदाज मला लावायचा नाही. अधिकृत उत्तरासाठी मी HR ला प्रश्न विचारू शकतो. करू का?",
     "என்னிடம் உள்ள கொள்கை ஆவணங்களில் இதைக் காணவில்லை; நிறுவனக் கொள்கையை ஊகிக்க விரும்பவில்லை. அதிகாரப்பூர்வ பதிலுக்காக HR-இடம் கேட்கலாம். கேட்கவா?")
_add("rag_empty", "No policy documents have been uploaded yet, so I can't answer policy questions from the handbook. I can raise this with HR so you get the official answer. Would you like me to?",
     "अभी तक कोई नीति दस्तावेज़ अपलोड नहीं हुए हैं, इसलिए मैं हैंडबुक से नीति संबंधी प्रश्नों का उत्तर नहीं दे सकता। मैं इसे HR के सामने रख सकता हूँ। क्या मैं ऐसा करूँ?",
     "Aún no se han subido documentos de políticas, así que no puedo responder desde el manual. Puedo plantearlo a RR. HH. para que tengas la respuesta oficial. ¿Quieres que lo haga?",
     "Aucun document de politique n'a encore été téléversé, je ne peux donc pas répondre à partir du manuel. Je peux poser la question aux RH pour que vous ayez la réponse officielle. Voulez-vous que je le fasse ?",
     "Es wurden noch keine Richtliniendokumente hochgeladen, daher kann ich Fragen nicht aus dem Handbuch beantworten. Ich kann das an HR weitergeben, damit du die offizielle Antwort erhältst. Soll ich das tun?",
     "अजून कोणतेही धोरण कागदपत्र अपलोड झालेले नाही, त्यामुळे मी हँडबुकमधून उत्तर देऊ शकत नाही. अधिकृत उत्तरासाठी हे HR ला कळवू शकतो. करू का?",
     "இன்னும் கொள்கை ஆவணங்கள் பதிவேற்றப்படவில்லை; எனவே கையேட்டிலிருந்து பதில் தர முடியாது. அதிகாரப்பூர்வ பதிலுக்காக HR-இடம் கேட்கலாம். கேட்கவா?")
_add("rag_unavailable", "The policy knowledge base is temporarily unavailable. Please check with HR for the official answer, or try again in a moment.",
     "नीति ज्ञान-भंडार अभी अस्थायी रूप से उपलब्ध नहीं है। आधिकारिक उत्तर के लिए कृपया HR से पूछें, या थोड़ी देर में फिर कोशिश करें।",
     "La base de conocimiento de políticas no está disponible temporalmente. Consulta con RR. HH. la respuesta oficial o inténtalo de nuevo en un momento.",
     "La base de connaissances des politiques est temporairement indisponible. Veuillez demander la réponse officielle aux RH ou réessayer dans un instant.",
     "Die Richtlinien-Wissensdatenbank ist vorübergehend nicht verfügbar. Frage bitte HR nach der offiziellen Antwort oder versuche es gleich noch einmal.",
     "धोरण ज्ञानसंग्रह तात्पुरता उपलब्ध नाही. अधिकृत उत्तरासाठी कृपया HR ला विचारा किंवा थोड्या वेळाने पुन्हा प्रयत्न करा.",
     "கொள்கை அறிவுத் தளம் தற்காலிகமாகக் கிடைக்கவில்லை. அதிகாரப்பூர்வ பதிலுக்கு HR-இடம் கேளுங்கள் அல்லது சிறிது நேரம் கழித்து முயற்சிக்கவும்.")
_add("demo_mode", "I'm running in demo mode without an AI model, so I can't chat freely. I can still help with leave, tickets, reminders and policy questions - what do you need?",
     "मैं बिना AI मॉडल के डेमो मोड में चल रहा हूँ, इसलिए खुलकर बातचीत नहीं कर सकता। फिर भी छुट्टी, टिकट, रिमाइंडर और नीति संबंधी सवालों में मदद कर सकता हूँ - आपको क्या चाहिए?",
     "Estoy en modo demo sin modelo de IA, así que no puedo charlar libremente. Aun así puedo ayudar con permisos, tickets, recordatorios y preguntas de políticas: ¿qué necesitas?",
     "Je fonctionne en mode démo sans modèle d'IA, donc je ne peux pas discuter librement. Je peux quand même aider pour les congés, les tickets, les rappels et les questions de politique - de quoi avez-vous besoin ?",
     "Ich laufe im Demomodus ohne KI-Modell und kann daher nicht frei chatten. Bei Urlaub, Tickets, Erinnerungen und Richtlinienfragen helfe ich trotzdem - was brauchst du?",
     "मी AI मॉडेलशिवाय डेमो मोडमध्ये आहे, त्यामुळे मोकळेपणाने गप्पा मारू शकत नाही. तरीही रजा, तिकिटे, स्मरणपत्रे आणि धोरणाबाबत मदत करू शकतो - काय हवे आहे?",
     "நான் AI மாடல் இல்லாத டெமோ முறையில் இயங்குகிறேன், எனவே சுதந்திரமாகப் பேச முடியாது. விடுப்பு, டிக்கெட், நினைவூட்டல், கொள்கை கேள்விகளுக்கு உதவலாம் - என்ன தேவை?")
_add("model_down", "I'm having trouble reaching my language service right now. I can still help with leave, tickets, reminders and policy questions - what do you need?",
     "मुझे अभी अपनी भाषा सेवा तक पहुँचने में दिक्कत हो रही है। फिर भी छुट्टी, टिकट, रिमाइंडर और नीति संबंधी सवालों में मदद कर सकता हूँ - आपको क्या चाहिए?",
     "Tengo problemas para conectar con mi servicio de lenguaje. Aun así puedo ayudar con permisos, tickets, recordatorios y preguntas de políticas: ¿qué necesitas?",
     "J'ai du mal à joindre mon service de langage pour le moment. Je peux quand même aider pour les congés, les tickets, les rappels et les questions de politique - de quoi avez-vous besoin ?",
     "Ich habe gerade Probleme, meinen Sprachdienst zu erreichen. Bei Urlaub, Tickets, Erinnerungen und Richtlinienfragen helfe ich trotzdem - was brauchst du?",
     "मला सध्या माझ्या भाषा सेवेपर्यंत पोहोचण्यात अडचण येत आहे. तरीही रजा, तिकिटे, स्मरणपत्रे आणि धोरणाबाबत मदत करू शकतो - काय हवे आहे?",
     "என் மொழிச் சேவையை இப்போது அணுக முடியவில்லை. விடுப்பு, டிக்கெட், நினைவூட்டல், கொள்கை கேள்விகளுக்கு உதவலாம் - என்ன தேவை?")
_add("stream_down", "Sorry — I can't reach my language service right now, so I can't answer that properly. Your message is saved. Please try again in a moment, or raise a ticket and HR will pick it up.",
     "क्षमा करें — मैं अभी अपनी भाषा सेवा तक नहीं पहुँच पा रहा, इसलिए सही उत्तर नहीं दे सकता। आपका संदेश सहेजा गया है। कृपया थोड़ी देर में फिर कोशिश करें, या टिकट बनाएँ और HR इसे देखेगा।",
     "Lo siento: no puedo conectar con mi servicio de lenguaje, así que no puedo responder bien. Tu mensaje está guardado. Inténtalo de nuevo en un momento o crea un ticket y RR. HH. lo atenderá.",
     "Désolé — je n'arrive pas à joindre mon service de langage, je ne peux donc pas bien répondre. Votre message est enregistré. Réessayez dans un instant ou créez un ticket et les RH s'en occuperont.",
     "Entschuldigung — ich erreiche meinen Sprachdienst gerade nicht und kann das nicht richtig beantworten. Deine Nachricht ist gespeichert. Versuche es gleich noch einmal oder erstelle ein Ticket, dann kümmert sich HR.",
     "क्षमस्व — मी सध्या माझ्या भाषा सेवेपर्यंत पोहोचू शकत नाही, त्यामुळे नीट उत्तर देऊ शकत नाही. तुमचा संदेश जतन केला आहे. थोड्या वेळाने पुन्हा प्रयत्न करा किंवा तिकीट तयार करा, HR पाहील.",
     "மன்னிக்கவும் — என் மொழிச் சேவையை இப்போது அணுக முடியவில்லை, எனவே சரியாகப் பதிலளிக்க முடியாது. உங்கள் செய்தி சேமிக்கப்பட்டது. சிறிது நேரம் கழித்து முயற்சிக்கவும் அல்லது டிக்கெட் உருவாக்குங்கள்; HR பார்க்கும்.")
_add("error_generic", "Mark is having a moment. Please try again shortly.",
     "Mark को अभी थोड़ी दिक्कत हो रही है। कृपया कुछ देर में फिर कोशिश करें।", "Mark tiene un problema momentáneo. Inténtalo de nuevo en breve.",
     "Mark rencontre un petit souci. Veuillez réessayer dans un instant.", "Mark hat gerade ein Problem. Bitte versuche es gleich noch einmal.",
     "Mark ला सध्या थोडी अडचण येत आहे. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.", "Mark-இல் தற்காலிகச் சிக்கல். சிறிது நேரம் கழித்து முயற்சிக்கவும்.")
_add("error_respond", "I'm having trouble responding right now. Please try again in a moment.",
     "मुझे अभी उत्तर देने में दिक्कत हो रही है। कृपया थोड़ी देर में फिर कोशिश करें।", "Tengo problemas para responder ahora mismo. Inténtalo de nuevo en un momento.",
     "J'ai du mal à répondre pour le moment. Veuillez réessayer dans un instant.", "Ich habe gerade Probleme zu antworten. Bitte versuche es gleich noch einmal.",
     "मला सध्या उत्तर देण्यात अडचण येत आहे. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.", "இப்போது பதிலளிப்பதில் சிக்கல் உள்ளது. சிறிது நேரம் கழித்து முயற்சிக்கவும்.")

# greetings (not matched from English: the English greeting is random, so these are used directly)
GREETINGS = {
    "neutral": {
        "hi": "नमस्ते! मैं Mark हूँ। आज मैं आपकी किस बारे में मदद कर सकता हूँ?",
        "es": "¡Hola! Soy Mark. ¿En qué puedo ayudarte hoy?",
        "fr": "Bonjour ! Je suis Mark. En quoi puis-je vous aider aujourd'hui ?",
        "de": "Hallo! Ich bin Mark. Wobei kann ich dir heute helfen?",
        "mr": "नमस्कार! मी Mark. आज मी तुम्हाला कशात मदत करू?",
        "ta": "வணக்கம்! நான் Mark. இன்று நான் உங்களுக்கு எப்படி உதவலாம்?",
    },
    "support": {
        "hi": "मैं आपके साथ हूँ। बताइए, क्या चल रहा है?",
        "es": "Estoy aquí contigo. Cuéntame, ¿qué está pasando?",
        "fr": "Je suis là pour vous. Dites-moi, que se passe-t-il ?",
        "de": "Ich bin für dich da. Erzähl mir, was los ist.",
        "mr": "मी तुमच्यासोबत आहे. सांगा, काय चालले आहे?",
        "ta": "நான் உங்களுடன் இருக்கிறேன். சொல்லுங்கள், என்ன நடக்கிறது?",
    },
}

# ----------------------------------------------------------------------------
# Crisis support (fixed, reviewed text; local helplines where known)
# ----------------------------------------------------------------------------
CRISIS: Dict[str, Dict[str, str]] = {
    "en": {
        "intro": "I'm really glad you told me, and I'm taking what you said seriously. You don't have to go through this alone.",
        "emergency": "If you might act on these thoughts or you are in immediate danger, please call your local emergency number right now (112 in India, 988 in the US, 999 in the UK) or go to the nearest emergency room, and ask someone you trust to stay with you.",
        "support": "Free, confidential support you can reach right now",
        "hr": "I've also let HR's wellbeing contact know, so a real person can check in with you privately. They are told only that you may be struggling, not what you wrote, and your manager will not be informed.",
        "close": "I'm here and listening. Would you like to tell me more about what's going on?",
    },
    "hi": {
        "intro": "आपने मुझे बताया, यह अच्छा हुआ, और मैं आपकी बात को गंभीरता से ले रहा हूँ। आपको यह सब अकेले नहीं सहना है।",
        "emergency": "अगर आपको लगता है कि आप इन विचारों पर अमल कर सकते हैं या आप तुरंत खतरे में हैं, तो कृपया अभी अपने स्थानीय आपातकालीन नंबर पर कॉल करें (भारत में 112), या नज़दीकी अस्पताल के आपातकालीन विभाग जाएँ, और किसी भरोसेमंद व्यक्ति से अपने साथ रहने को कहें। भारत में Tele-MANAS (14416 या 1-800-891-4416) 24 घंटे निःशुल्क मानसिक स्वास्थ्य सहायता देता है।",
        "support": "निःशुल्क और गोपनीय सहायता जो आप अभी पा सकते हैं",
        "hr": "मैंने HR के वेलबीइंग संपर्क को भी बता दिया है ताकि कोई व्यक्ति आपसे निजी तौर पर बात कर सके। उन्हें सिर्फ़ इतना बताया गया है कि आप मुश्किल में हो सकते हैं, आपने क्या लिखा यह नहीं, और आपके मैनेजर को सूचित नहीं किया जाएगा।",
        "close": "मैं यहाँ हूँ और सुन रहा हूँ। क्या आप बताना चाहेंगे कि क्या चल रहा है?",
    },
    "es": {
        "intro": "Me alegra mucho que me lo hayas contado, y me tomo en serio lo que dices. No tienes que pasar por esto solo/a.",
        "emergency": "Si podrías actuar según estos pensamientos o estás en peligro inmediato, llama ahora mismo a tu número de emergencias local (112 en España y en la Unión Europea) o acude a urgencias, y pide a alguien de confianza que se quede contigo. En España puedes llamar gratis y en cualquier momento a la línea 024 de atención a la conducta suicida.",
        "support": "Apoyo gratuito y confidencial al que puedes acceder ahora",
        "hr": "También he avisado al contacto de bienestar de RR. HH. para que una persona real pueda hablar contigo en privado. Solo se les dice que podrías estar pasando por un mal momento, no lo que escribiste, y tu responsable no será informado.",
        "close": "Estoy aquí y te escucho. ¿Quieres contarme más sobre lo que está pasando?",
    },
    "fr": {
        "intro": "Je suis vraiment content que vous m'en ayez parlé et je prends ce que vous dites très au sérieux. Vous n'avez pas à traverser cela seul(e).",
        "emergency": "Si vous risquez de passer à l'acte ou si vous êtes en danger immédiat, appelez dès maintenant votre numéro d'urgence local (112 en Europe, 15 le SAMU en France) ou rendez-vous aux urgences, et demandez à une personne de confiance de rester avec vous. En France, le 3114 (numéro national de prévention du suicide) est gratuit et joignable 24 h/24.",
        "support": "Un soutien gratuit et confidentiel que vous pouvez joindre maintenant",
        "hr": "J'ai aussi prévenu le contact bien-être des RH, afin qu'une vraie personne puisse prendre de vos nouvelles en privé. Ils savent seulement que vous traversez peut-être une période difficile, pas ce que vous avez écrit, et votre manager ne sera pas informé.",
        "close": "Je suis là et je vous écoute. Voulez-vous m'en dire plus sur ce qui se passe ?",
    },
    "de": {
        "intro": "Ich bin wirklich froh, dass du mir das erzählt hast, und nehme es sehr ernst. Du musst da nicht allein durch.",
        "emergency": "Wenn du diesen Gedanken folgen könntest oder in akuter Gefahr bist, ruf bitte jetzt den Notruf an (112 in Deutschland und Österreich, 144 in der Schweiz) oder geh in die nächste Notaufnahme, und bitte eine vertraute Person, bei dir zu bleiben. Die Telefonseelsorge in Deutschland ist kostenlos und rund um die Uhr erreichbar: 0800 111 0 111 oder 0800 111 0 222 (Österreich: 142, Schweiz: 143).",
        "support": "Kostenlose, vertrauliche Unterstützung, die du jetzt erreichen kannst",
        "hr": "Ich habe außerdem die Wohlbefindens-Kontaktperson von HR informiert, damit sich ein Mensch privat bei dir melden kann. Sie erfahren nur, dass es dir vielleicht nicht gut geht, nicht was du geschrieben hast, und deine Führungskraft wird nicht informiert.",
        "close": "Ich bin da und höre zu. Möchtest du mir mehr darüber erzählen, was los ist?",
    },
    "mr": {
        "intro": "तुम्ही मला सांगितलेत याचा मला आनंद आहे आणि तुमचे बोलणे मी गांभीर्याने घेत आहे. हे सगळे तुम्हाला एकट्याने सहन करायचे नाही.",
        "emergency": "या विचारांनुसार कृती करण्याची शक्यता वाटत असेल किंवा तुम्ही तात्काळ धोक्यात असाल, तर कृपया आत्ताच तुमच्या स्थानिक आपत्कालीन क्रमांकावर (भारतात 112) फोन करा किंवा जवळच्या रुग्णालयाच्या आपत्कालीन विभागात जा, आणि विश्वासू व्यक्तीला सोबत राहायला सांगा. भारतात Tele-MANAS (14416 किंवा 1-800-891-4416) 24 तास मोफत मानसिक आरोग्य सहाय्य देते.",
        "support": "मोफत आणि गोपनीय मदत जी तुम्ही आत्ता मिळवू शकता",
        "hr": "मी HR च्या वेलबीइंग संपर्काला देखील कळवले आहे, जेणेकरून कोणीतरी तुमच्याशी खाजगीत बोलू शकेल. त्यांना फक्त तुम्ही अडचणीत असू शकता एवढेच सांगितले आहे, तुम्ही काय लिहिले ते नाही, आणि तुमच्या व्यवस्थापकाला कळवले जाणार नाही.",
        "close": "मी इथे आहे आणि ऐकत आहे. काय चालले आहे ते अधिक सांगाल का?",
    },
    "ta": {
        "intro": "நீங்கள் என்னிடம் சொன்னது நல்லது; நீங்கள் சொன்னதை நான் மிகவும் தீவிரமாக எடுத்துக்கொள்கிறேன். இதை நீங்கள் தனியாகச் சமாளிக்க வேண்டியதில்லை.",
        "emergency": "இந்த எண்ணங்களின்படி செயல்படக்கூடும் என்று தோன்றினால் அல்லது உடனடி ஆபத்தில் இருந்தால், உடனே உங்கள் அவசர எண்ணை அழையுங்கள் (இந்தியாவில் 112) அல்லது அருகிலுள்ள மருத்துவமனையின் அவசரப் பிரிவுக்குச் செல்லுங்கள்; நம்பிக்கையான ஒருவரை உங்களுடன் இருக்கச் சொல்லுங்கள். இந்தியாவில் Tele-MANAS (14416 அல்லது 1-800-891-4416) 24 மணி நேரமும் இலவச மனநல உதவி வழங்குகிறது; தமிழ்நாட்டில் Sneha: 044-24640050.",
        "support": "நீங்கள் இப்போதே அணுகக்கூடிய இலவச, ரகசிய உதவி",
        "hr": "HR-இன் நலன் தொடர்பாளருக்கும் தெரிவித்துள்ளேன்; ஒரு நபர் உங்களிடம் தனிப்பட்ட முறையில் பேச முடியும். நீங்கள் சிரமத்தில் இருக்கலாம் என்று மட்டுமே அவர்களுக்குச் சொல்லப்பட்டுள்ளது, நீங்கள் எழுதியது அல்ல; உங்கள் மேலாளருக்குத் தெரிவிக்கப்படாது.",
        "close": "நான் இங்கே இருக்கிறேன், கேட்கிறேன். என்ன நடக்கிறது என்பதை மேலும் சொல்ல விரும்புகிறீர்களா?",
    },
}


# ----------------------------------------------------------------------------
# Lookup and localisation
# ----------------------------------------------------------------------------

def t(key: str, lang: str, **kwargs: str) -> str:
    """Translated fixed reply for ``key`` (English when the language is unknown)."""
    en, tr = _E[key]
    text = en if lang in (None, "en") else tr.get(lang, en)
    return text.format(**kwargs) if kwargs else text


def english(key: str) -> str:
    return _E[key][0]


def _template_regex(en: str) -> "re.Pattern[str]":
    parts = re.split(r"(\{\w+\})", en)
    out = []
    for p in parts:
        m = re.fullmatch(r"\{(\w+)\}", p)
        out.append(f"(?P<{m.group(1)}>.+?)" if m else re.escape(p))
    return re.compile("".join(out), re.DOTALL)


_RULES: Optional[List[Tuple[str, "re.Pattern[str]"]]] = None
_PREFIX_KEYS = ("done_appt", "done_expense", "done_shift", "done_document")
_ALIASES = {
    "start_invalid": ("start_invalid",),
}


def _rules() -> List[Tuple[str, "re.Pattern[str]"]]:
    global _RULES
    if _RULES is None:
        rules = []
        for key, (en, _tr) in _E.items():
            if key in ("pending_note", "switch", "leave_balance_used", "leave_done"):
                continue
            rules.append((key, _template_regex(en)))
        _RULES = rules
    return _RULES


def _rag_aliases() -> Dict[str, str]:
    """Policy answers whose English text lives in the RAG module (kept in sync by import)."""
    out: Dict[str, str] = {}
    try:
        from ..rag import rag_orchestrator as r

        out[r.NO_MATCH_ANSWER] = "rag_no_match"
        out[r.EMPTY_KB_ANSWER] = "rag_empty"
        out[r.UNAVAILABLE_ANSWER] = "rag_unavailable"
    except Exception:
        pass
    return out


def _flow_label(label: str, lang: str) -> str:
    return FLOW_LABELS.get(label, {}).get(lang, label)


def _localize_confirm(text: str, lang: str) -> Optional[str]:
    tail_en = english("say_yes")
    if not text.endswith(tail_en):
        return None
    body = text[: -len(tail_en)].rstrip()
    header_en = next((h for h in HEADERS if body.startswith(h)), None)
    if header_en is None:
        return None
    rest = body[len(header_en):].strip()
    out = [HEADERS[header_en][1][lang]]
    if header_en == "Ready to send this to HR?":
        for flag in ("Not anonymous", "Anonymous"):
            if rest.endswith(flag):
                rest, anon = rest[: -len(flag)].rstrip(), flag
                break
        else:
            anon = None
    else:
        anon = None
    m = re.match(r"From (\S+) to (\S+?)(?=\s(?:Type|Reason):|$)", rest)
    if m:
        out.append(_FROM_TO[lang].format(a=m.group(1), b=m.group(2)))
        rest = rest[m.end():].strip()
    labelrx = re.compile(r"(?:^|\s)(" + "|".join(k for k in LABELS if k not in ("Anonymous", "Not anonymous")) + r"):\s")
    matches = list(labelrx.finditer(rest))
    for i, mm in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(rest)
        out.append(f"{LABELS[mm.group(1)][lang]}: {rest[mm.end():end].strip()}")
    if anon:
        out.append(LABELS[anon][lang])
    out.append(t("say_yes", lang))
    return " ".join(out)


# Decorations the English pipeline appends to a reply. They are translated on their own so the
# core reply can still be matched against the catalogue (a repeated flow prompt carries both).
CANCEL_HINT_EN = " (Say 'cancel' any time to stop.)"
CLOSING_EN = " Let me know if you need anything else."
CANCEL_HINT: Dict[str, str] = {
    "hi": " (रोकने के लिए कभी भी 'cancel' लिखें।)",
    "es": " (Escribe 'cancelar' en cualquier momento para detenerte.)",
    "fr": " (Dites 'annuler' à tout moment pour arrêter.)",
    "de": " (Schreibe jederzeit 'abbrechen', um zu stoppen.)",
    "mr": " (थांबण्यासाठी कधीही 'cancel' लिहा.)",
    "ta": " (நிறுத்த எப்போது வேண்டுமானாலும் 'cancel' என்று எழுதுங்கள்.)",
}
CLOSING: Dict[str, str] = {
    "hi": " अगर और कुछ चाहिए तो बताइए।",
    "es": " Dime si necesitas algo más.",
    "fr": " Dites-moi si vous avez besoin d'autre chose.",
    "de": " Sag Bescheid, wenn du noch etwas brauchst.",
    "mr": " आणखी काही हवे असल्यास सांगा.",
    "ta": " வேறு ஏதாவது தேவையென்றால் சொல்லுங்கள்.",
}


def localize_reply(text: str, lang: str) -> str:
    """Translate a known English fixed reply into ``lang``; unknown text is returned unchanged."""
    if not text or lang in (None, "en") or lang not in LANGS:
        return text
    stripped = text.strip()

    # Peel off appended decorations, localize the core, then re-attach translated decorations.
    tail = ""
    changed = True
    while changed:
        changed = False
        if stripped.endswith(CLOSING_EN.strip()) and stripped != CLOSING_EN.strip():
            stripped = stripped[: -len(CLOSING_EN.strip())].rstrip()
            tail = CLOSING.get(lang, CLOSING_EN) + tail
            changed = True
        if stripped.endswith(CANCEL_HINT_EN.strip()) and stripped != CANCEL_HINT_EN.strip():
            stripped = stripped[: -len(CANCEL_HINT_EN.strip())].rstrip()
            tail = CANCEL_HINT.get(lang, CANCEL_HINT_EN) + tail
            changed = True
    if tail:
        return localize_reply(stripped, lang) + tail

    alias = _rag_aliases().get(stripped)
    if alias:
        return t(alias, lang)

    # "Got it, switching gears from X to Y. <reply>" prefix
    m = re.match(r"Got it, switching gears from (.+?) to (.+?)\. (.*)$", stripped, re.DOTALL)
    if m:
        a = _flow_label(m.group(1), lang)
        b = _flow_label(m.group(2), lang)
        return f"{t('switch', lang, a=a, b=b)} {localize_reply(m.group(3), lang)}"

    # Leave submitted (with optional get-well suffix)
    m = re.fullmatch(
        r"Done! (\d+)-day (.+?) leave from (\S+) to (\S+) submitted\. Your manager will review it soon\. 🗓️"
        + re.escape(LEAVE_EMPATHY_EN) + r"?",
        stripped,
    )
    if m:
        ltype = LEAVE_TYPES.get(m.group(2), {}).get(lang, m.group(2))
        out = t("leave_done", lang, days=m.group(1), ltype=ltype, start=m.group(3), end=m.group(4))
        if stripped.endswith(LEAVE_EMPATHY_EN.strip()):
            out += LEAVE_EMPATHY[lang]
        return out

    # Leave balance with optional pending note
    m = re.fullmatch(
        r"You've used \*\*(\d+) of (\d+) days\*\* so far this year, leaving \*\*(\d+) days\*\* to go\."
        r"(?: \((\d+) leave requests? still pending approval\))?",
        stripped,
    )
    if m:
        out = t("leave_balance_used", lang, used=m.group(1), total=m.group(2), rem=m.group(3))
        if m.group(4):
            out += t("pending_note", lang, p=m.group(4), s="")
        return out

    conf = _localize_confirm(stripped, lang)
    if conf:
        return conf

    # Request closings with an optional "(summary)" suffix
    for key in _PREFIX_KEYS:
        en = english(key)
        if stripped.startswith(en):
            suffix = stripped[len(en):].strip()
            return (t(key, lang) + (" " + suffix if suffix else "")).strip()

    for key, rx in _rules():
        mm = rx.fullmatch(stripped)
        if not mm:
            continue
        params = dict(mm.groupdict())
        if key == "cancelled" and "flow" in params:
            params["flow"] = _flow_label(params["flow"], lang)
        return t(key, lang, **params)
    return text


def crisis_text(lang: str, *, hr_notified: bool, hotline: str = "", website: str = "", emergency_override: str = "") -> str:
    c = CRISIS.get(lang) or CRISIS["en"]
    parts = [c["intro"], emergency_override.strip() or c["emergency"]]
    support = c["support"]
    if hotline:
        support += f": {hotline}"
    if website:
        support += f" ({website})"
    parts.append(support + ".")
    if hr_notified:
        parts.append(c["hr"])
    parts.append(c["close"])
    return "\n\n".join(parts)

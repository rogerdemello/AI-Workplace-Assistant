/** Chat language preference + browser speech helpers (pure, unit-tested). */

export type ChatLanguage = "auto" | "en" | "hi" | "es" | "fr" | "de" | "mr" | "ta";

export const CHAT_LANGUAGES: Array<{ code: ChatLanguage; label: string; native: string; speech: string }> = [
  { code: "auto", label: "Auto-detect", native: "Auto", speech: "" },
  { code: "en", label: "English", native: "English", speech: "en-US" },
  { code: "hi", label: "Hindi", native: "हिन्दी", speech: "hi-IN" },
  { code: "es", label: "Spanish", native: "Español", speech: "es-ES" },
  { code: "fr", label: "French", native: "Français", speech: "fr-FR" },
  { code: "de", label: "German", native: "Deutsch", speech: "de-DE" },
  { code: "mr", label: "Marathi", native: "मराठी", speech: "mr-IN" },
  { code: "ta", label: "Tamil", native: "தமிழ்", speech: "ta-IN" },
];

export function normalizeLanguage(value: unknown): ChatLanguage {
  const v = typeof value === "string" ? value.trim().toLowerCase().split(/[-_]/)[0] : "";
  return CHAT_LANGUAGES.some((l) => l.code === v) ? (v as ChatLanguage) : "auto";
}

/** BCP-47 locale for speech recognition/synthesis. "auto" follows the browser UI language. */
export function speechLocale(language: ChatLanguage, browserLang = "en-US"): string {
  const hit = CHAT_LANGUAGES.find((l) => l.code === language);
  return hit && hit.speech ? hit.speech : browserLang || "en-US";
}

export function languageLabel(code: string | undefined | null): string | null {
  if (!code) return null;
  const hit = CHAT_LANGUAGES.find((l) => l.code === code.trim().toLowerCase().split(/[-_]/)[0] && l.code !== "auto");
  return hit ? hit.label : code;
}

/** Joins interim and final speech results into the composer text without doubling spaces. */
export function mergeDictation(base: string, transcript: string): string {
  const t = transcript.trim();
  if (!t) return base;
  if (!base.trim()) return t;
  return `${base.replace(/\s+$/, "")} ${t}`;
}

/** Strips markdown/links so read-aloud does not speak symbols. */
export function speakableText(text: string): string {
  return text
    .replace(/https?:\/\/\S+/g, "link")
    .replace(/[*_`#>]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

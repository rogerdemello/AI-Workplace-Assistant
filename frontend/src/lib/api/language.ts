import { apiBaseUrl, readStoredSession } from "@/lib/api/client";
import { ensureSessionToken } from "@/lib/chat-api";
import { normalizeLanguage, type ChatLanguage } from "@/lib/chat-language";

const STORAGE_KEY = "mark.chat.language";

export function readLocalLanguage(): ChatLanguage {
  try {
    return normalizeLanguage(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    return "auto";
  }
}

function writeLocalLanguage(lang: ChatLanguage) {
  try {
    window.localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    /* storage unavailable */
  }
}

/** GET /api/v1/me/language. Falls back to the locally remembered choice if the endpoint is missing. */
export async function fetchLanguage(): Promise<ChatLanguage> {
  // Raw fetch (not getJson) so a missing endpoint never raises the global "something went wrong" toast.
  try {
    const token = await ensureSessionToken(readStoredSession());
    if (!token) return readLocalLanguage();
    const res = await fetch(`${apiBaseUrl()}/api/v1/me/language`, { headers: { Authorization: `Bearer ${token}` } });
    if (res.ok) {
      const row = (await res.json()) as { language?: unknown };
      if (typeof row?.language === "string") {
        const lang = normalizeLanguage(row.language);
        writeLocalLanguage(lang);
        return lang;
      }
    }
  } catch {
    /* offline: use the local choice */
  }
  return readLocalLanguage();
}

/** PUT /api/v1/me/language. Always remembers locally; the server call is best-effort and silent on failure. */
export async function saveLanguage(lang: ChatLanguage): Promise<boolean> {
  writeLocalLanguage(lang);
  const token = await ensureSessionToken(readStoredSession());
  if (!token) return false;
  try {
    const res = await fetch(`${apiBaseUrl()}/api/v1/me/language`, {
      method: "PUT",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ language: lang }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

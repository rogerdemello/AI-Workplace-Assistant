import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Parse a timestamp coming from the API. The backend stores naive UTC datetimes and
 * serialises them without a zone designator ("2026-11-28T06:30:00"); `new Date()` would
 * read those as *local* time and shift every "x ago" / SLA figure by the viewer's UTC offset.
 */
export function parseServerDate(value: string | number | Date | null | undefined): Date {
  if (value instanceof Date) return value;
  if (typeof value === "number") return new Date(value);
  if (!value) return new Date(NaN);
  const s = String(value).trim();
  const hasTime = /T\d{2}:\d{2}/.test(s) || /\d{2}:\d{2}:\d{2}/.test(s);
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(s);
  return new Date(hasTime && !hasZone ? s.replace(" ", "T") + "Z" : s);
}

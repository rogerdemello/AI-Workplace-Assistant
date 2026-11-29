import { getJson } from "@/lib/api/client";

const num = (v: unknown, d = 0): number => (typeof v === "number" && Number.isFinite(v) ? v : d);
const str = (v: unknown, d = ""): string => (typeof v === "string" ? v : d);
const rec = (v: unknown): Record<string, unknown> => (v && typeof v === "object" ? (v as Record<string, unknown>) : {});
const list = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? (v as Record<string, unknown>[]) : []);

export interface AttendanceSummary {
  month: string;
  hasData: boolean;
  daysWorked: number;
  workingDays: number;
  present: number;
  wfh: number;
  leave: number;
  absent: number;
  avgHours: number | null;
}
export interface PayslipBrief {
  id: string;
  month: string;
  net: number;
  gross: number;
  currency: string;
}
export interface HolidayBrief {
  date: string;
  name: string;
  weekday: string;
  optional: boolean;
}
export interface CareerBrief {
  hasData: boolean;
  currentTitle: string | null;
  targetTitle: string | null;
  gaps: Array<{ skill: string; required: number; current: number }>;
  courses: Array<{ id: string; title: string; skill: string; provider: string | null; url: string | null; hours: number | null }>;
}

export function parseAttendanceSummary(raw: unknown): AttendanceSummary | null {
  const r = rec(raw);
  if (!Object.keys(r).length) return null;
  return {
    month: str(r.month),
    hasData: Boolean(r.has_data),
    daysWorked: num(r.days_worked),
    workingDays: num(r.working_days_in_month),
    present: num(r.present),
    wfh: num(r.wfh),
    leave: num(r.leave),
    absent: num(r.absent),
    avgHours: typeof r.avg_hours === "number" ? r.avg_hours : null,
  };
}

export function parseLatestPayslip(raw: unknown): PayslipBrief | null {
  const first = list(rec(raw).payslips)[0];
  if (!first) return null;
  return { id: str(first.id), month: str(first.month), net: num(first.net), gross: num(first.gross), currency: str(first.currency, "INR") };
}

export function parseNextHoliday(raw: unknown): HolidayBrief | null {
  const r = rec(raw);
  const h = Object.keys(rec(r.next)).length ? rec(r.next) : list(r.holidays)[0];
  if (!h || !h.date) return null;
  return { date: str(h.date), name: str(h.name), weekday: str(h.weekday), optional: Boolean(h.optional) };
}

export function parseCareer(raw: unknown): CareerBrief | null {
  const r = rec(raw);
  if (!Object.keys(r).length) return null;
  return {
    hasData: Boolean(r.has_data),
    currentTitle: r.current_level ? str(rec(r.current_level).title) || null : null,
    targetTitle: r.target_level ? str(rec(r.target_level).title) || null : null,
    gaps: list(r.skills_gap).map((g) => ({ skill: str(g.skill), required: num(g.required), current: num(g.current) })),
    courses: list(r.suggested_courses).map((c) => ({
      id: str(c.id),
      title: str(c.title),
      skill: str(c.skill),
      provider: c.provider ? str(c.provider) : null,
      url: typeof c.url === "string" && /^https?:\/\//.test(c.url) ? c.url : null,
      hours: typeof c.duration_hours === "number" ? c.duration_hours : null,
    })),
  };
}

export function formatMoney(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
  } catch {
    return `${currency} ${Math.round(amount).toLocaleString()}`;
  }
}

export const getAttendanceSummary = async () => parseAttendanceSummary(await getJson("/api/v1/me/attendance/summary"));
export const getLatestPayslip = async () => parseLatestPayslip(await getJson("/api/v1/me/payslips?limit=1"));
export const getNextHoliday = async () => parseNextHoliday(await getJson("/api/v1/holidays?upcoming=true"));
export const getCareer = async () => parseCareer(await getJson("/api/v1/me/career"));

import { deleteJson, getJson, patchJson, postJson } from "@/lib/api/client";

export type SurveyStatus = "live" | "draft" | "closed";

export interface HrSurveyRow {
  id: string;
  title: string;
  status: SurveyStatus;
  responses: number;
  invited: number;
  sentiment: string;
  anonymous: boolean;
  questionCount: number;
}

export interface MySurveyRow {
  id: string;
  title: string;
  description: string | null;
  anonymous: boolean;
  questionCount: number;
  answered: boolean;
}

export interface QuestionResult {
  id: string;
  question: string;
  type: string;
  suppressed: boolean;
  answered: number;
  min?: number;
  max?: number;
  average?: number | null;
  distribution?: Array<{ value: number; count: number }>;
  enps?: { score: number; promoters: number; passives: number; detractors: number };
  options?: Array<{ option: string; count: number }>;
  texts?: string[];
}

export interface SurveyResults {
  title: string;
  isActive: boolean;
  anonymous: boolean;
  responseCount: number;
  invited: number;
  responseRate: number;
  minGroupSize: number;
  suppressed: boolean;
  questions: QuestionResult[];
  trend: Array<{ date: string; cumulative: number; averageScore: number | null }>;
}

const asNum = (v: unknown, d = 0): number => (typeof v === "number" && Number.isFinite(v) ? v : d);
const asArr = <T = Record<string, unknown>>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);

export async function listHrSurveys(): Promise<HrSurveyRow[] | null> {
  const rows = await getJson<Array<Record<string, unknown>>>("/api/v1/surveys/hr-summary");
  if (!rows) return null;
  return rows.map((r) => {
    const status = String(r.status ?? "live");
    return {
      id: String(r.id ?? ""),
      title: String(r.title ?? "Untitled survey"),
      status: status === "draft" || status === "closed" ? status : "live",
      responses: asNum(r.responses),
      invited: asNum(r.invited),
      sentiment: String(r.sentiment ?? "no_data"),
      anonymous: Boolean(r.allow_anonymous),
      questionCount: asNum(r.question_count),
    };
  });
}

export async function listMySurveys(): Promise<MySurveyRow[] | null> {
  const rows = await getJson<Array<Record<string, unknown>>>("/api/v1/surveys/mine");
  if (!rows) return null;
  return rows.map((r) => ({
    id: String(r.id ?? ""),
    title: String(r.title ?? "Untitled survey"),
    description: r.description ? String(r.description) : null,
    anonymous: Boolean(r.allow_anonymous),
    questionCount: asNum(r.question_count),
    answered: Boolean(r.answered),
  }));
}

export async function saveSurvey(input: {
  title: string;
  description?: string;
  anonymous: boolean;
  questions: Array<Record<string, unknown>>;
  publish: boolean;
}): Promise<string | null> {
  const row = await postJson<Record<string, unknown>>("/api/v1/surveys", {
    title: input.title.trim(),
    description: input.description?.trim() || null,
    allow_anonymous: input.anonymous,
    questions: input.questions,
    is_active: input.publish,
  });
  return row?.id ? String(row.id) : null;
}

export async function setSurveyActive(id: string, active: boolean): Promise<boolean> {
  return Boolean(await patchJson(`/api/v1/surveys/${id}`, { is_active: active }));
}

export async function deleteSurvey(id: string): Promise<boolean> {
  return Boolean(await deleteJson(`/api/v1/surveys/${id}`));
}

export async function getSurveyResults(id: string): Promise<SurveyResults | null> {
  const r = await getJson<Record<string, unknown>>(`/api/v1/surveys/${id}/results`);
  if (!r) return null;
  return {
    title: String(r.title ?? "Survey"),
    isActive: Boolean(r.is_active),
    anonymous: Boolean(r.anonymous),
    responseCount: asNum(r.response_count),
    invited: asNum(r.invited),
    responseRate: asNum(r.response_rate),
    minGroupSize: asNum(r.min_group_size, 5),
    suppressed: Boolean(r.suppressed),
    questions: asArr(r.questions).map((q) => ({
      id: String(q.id ?? ""),
      question: String(q.question ?? ""),
      type: String(q.type ?? "text"),
      suppressed: Boolean(q.suppressed),
      answered: asNum(q.answered),
      min: typeof q.min === "number" ? q.min : undefined,
      max: typeof q.max === "number" ? q.max : undefined,
      average: typeof q.average === "number" ? q.average : null,
      distribution: Array.isArray(q.distribution)
        ? asArr(q.distribution).map((d) => ({ value: asNum(d.value), count: asNum(d.count) }))
        : undefined,
      enps:
        q.enps && typeof q.enps === "object"
          ? {
              score: asNum((q.enps as Record<string, unknown>).score),
              promoters: asNum((q.enps as Record<string, unknown>).promoters),
              passives: asNum((q.enps as Record<string, unknown>).passives),
              detractors: asNum((q.enps as Record<string, unknown>).detractors),
            }
          : undefined,
      options: Array.isArray(q.options)
        ? asArr(q.options).map((o) => ({ option: String(o.option ?? ""), count: asNum(o.count) }))
        : undefined,
      texts: Array.isArray(q.texts) ? (q.texts as unknown[]).map(String) : undefined,
    })),
    trend: asArr(r.trend).map((t) => ({
      date: String(t.date ?? ""),
      cumulative: asNum(t.cumulative_responses),
      averageScore: typeof t.average_score === "number" ? t.average_score : null,
    })),
  };
}

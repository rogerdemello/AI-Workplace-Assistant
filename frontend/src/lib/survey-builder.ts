/** Pure logic for the HR survey builder and results view (kept free of React/network so it is unit-testable). */

export type BuilderQuestionKind = "rating" | "nps" | "choice" | "text";

export interface BuilderQuestion {
  key: string;
  kind: BuilderQuestionKind;
  text: string;
  options: string[];
  required: boolean;
}

export const QUESTION_KIND_LABELS: Record<BuilderQuestionKind, string> = {
  rating: "Rating (1–5)",
  nps: "Scale / eNPS (0–10)",
  choice: "Single choice",
  text: "Free text",
};

export const MAX_QUESTIONS = 30;

export function newBuilderQuestion(kind: BuilderQuestionKind = "rating"): BuilderQuestion {
  const key = `k${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  return { key, kind, text: "", options: kind === "choice" ? ["", ""] : [], required: true };
}

export function validateBuilder(title: string, questions: BuilderQuestion[]): string[] {
  const errors: string[] = [];
  if (!title.trim()) errors.push("Give the survey a title.");
  if (questions.length === 0) errors.push("Add at least one question.");
  if (questions.length > MAX_QUESTIONS) errors.push(`A survey can have at most ${MAX_QUESTIONS} questions.`);
  questions.forEach((q, i) => {
    if (!q.text.trim()) errors.push(`Question ${i + 1} needs text.`);
    if (q.kind === "choice") {
      const opts = cleanOptions(q.options);
      if (opts.length < 2) errors.push(`Question ${i + 1} needs at least two options.`);
      if (new Set(opts.map((o) => o.toLowerCase())).size !== opts.length) {
        errors.push(`Question ${i + 1} has duplicate options.`);
      }
    }
  });
  return errors;
}

export function cleanOptions(options: string[]): string[] {
  return options.map((o) => o.trim()).filter(Boolean);
}

/** The payload shape the backend validates answers against. */
export function buildQuestionPayload(questions: BuilderQuestion[]): Array<Record<string, unknown>> {
  return questions.map((q, i) => {
    const base = { id: `q${i + 1}`, question: q.text.trim(), required: q.required };
    switch (q.kind) {
      case "rating":
        return { ...base, type: "rating", min: 1, max: 5 };
      case "nps":
        return { ...base, type: "nps", min: 0, max: 10 };
      case "choice":
        return { ...base, type: "choice", options: cleanOptions(q.options) };
      default:
        return { ...base, type: "text" };
    }
  });
}

/** Inclusive numeric range a rating-style question is answered on. Legacy rating questions without bounds were 0–10. */
export function scaleBounds(q: { type: string; min?: number; max?: number }): { min: number; max: number } {
  const max = typeof q.max === "number" ? q.max : 10;
  const min = typeof q.min === "number" ? q.min : 0;
  return { min, max };
}

export function enpsBand(score: number): "positive" | "neutral" | "negative" {
  if (score >= 30) return "positive";
  if (score >= 0) return "neutral";
  return "negative";
}

export function formatPercent(part: number, whole: number): string {
  if (!whole) return "—";
  return `${Math.min(100, Math.round((part / whole) * 100))}%`;
}

/** Bar width (0–100) for a distribution bucket relative to the largest bucket. */
export function barWidth(count: number, maxCount: number): number {
  if (!maxCount || count <= 0) return 0;
  return Math.max(4, Math.round((count / maxCount) * 100));
}

/** SVG polyline points for a 0–100 series (null values are skipped). */
export function sparklinePoints(values: Array<number | null>, width: number, height: number): string {
  const pts: string[] = [];
  const n = values.length;
  values.forEach((v, i) => {
    if (v == null) return;
    const x = n === 1 ? width / 2 : (i / (n - 1)) * width;
    const y = height - (Math.max(0, Math.min(100, v)) / 100) * height;
    pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
  });
  return pts.join(" ");
}

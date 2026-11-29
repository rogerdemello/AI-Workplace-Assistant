import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { getSurveyResults, type QuestionResult, type SurveyResults } from "@/lib/api/surveys";
import { barWidth, enpsBand, sparklinePoints } from "@/lib/survey-builder";

interface Props {
  surveyId: string | null;
  onClose: () => void;
}

export function SurveyResultsDialog({ surveyId, onClose }: Props) {
  const [results, setResults] = useState<SurveyResults | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");

  useEffect(() => {
    if (!surveyId) {
      setResults(null);
      setState("idle");
      return;
    }
    setState("loading");
    void getSurveyResults(surveyId).then((r) => {
      setResults(r);
      setState(r ? "idle" : "error");
    });
  }, [surveyId]);

  return (
    <Dialog open={Boolean(surveyId)} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[88vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{results?.title ?? "Survey results"}</DialogTitle>
          <DialogDescription>
            {results?.anonymous ? "Anonymous survey — no names are ever shown." : "Aggregated results. Individual answers are not attributed."}
          </DialogDescription>
        </DialogHeader>

        {state === "loading" && <div className="py-8 text-sm text-muted-foreground">Loading results…</div>}
        {state === "error" && <div className="py-8 text-sm text-danger">Could not load results.</div>}

        {results && (
          <div className="space-y-6">
            <div className="grid grid-cols-3 gap-3">
              <Stat label="Responses" value={String(results.responseCount)} />
              <Stat label="Invited" value={String(results.invited)} />
              <Stat label="Response rate" value={`${results.responseRate}%`} />
            </div>

            {results.suppressed ? (
              <div className="rounded-xl border border-border bg-secondary/50 p-4 text-sm flex gap-3">
                <ShieldCheck className="size-5 shrink-0 text-accent" />
                <div>
                  <div className="font-medium">Results hidden to protect privacy</div>
                  <div className="text-muted-foreground mt-0.5">
                    Answers appear once at least {results.minGroupSize} people have responded
                    ({results.responseCount} so far). This stops small groups from being identified.
                  </div>
                </div>
              </div>
            ) : (
              <>
                {results.trend.some((t) => t.averageScore != null) && <Trend trend={results.trend} />}
                {results.questions.map((q) => (
                  <QuestionBlock key={q.id} q={q} />
                ))}
              </>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border p-3">
      <div className="font-display text-2xl tracking-tight">{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
    </div>
  );
}

function Trend({ trend }: { trend: SurveyResults["trend"] }) {
  const points = sparklinePoints(trend.map((t) => t.averageScore), 300, 60);
  const last = [...trend].reverse().find((t) => t.averageScore != null);
  return (
    <div className="rounded-xl border border-border p-4">
      <div className="flex items-baseline justify-between">
        <div className="text-xs uppercase tracking-[0.16em] text-muted-foreground">Trend — running average score</div>
        <div className="text-sm font-medium">{last?.averageScore}/100</div>
      </div>
      <svg viewBox="0 0 300 60" className="w-full h-16 mt-2" role="img" aria-label="Average score over time">
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" className="text-accent" />
      </svg>
      <div className="flex justify-between text-[11px] text-muted-foreground">
        <span>{trend[0]?.date}</span>
        <span>{trend[trend.length - 1]?.date}</span>
      </div>
    </div>
  );
}

function QuestionBlock({ q }: { q: QuestionResult }) {
  return (
    <div className="rounded-xl border border-border p-4 space-y-3" data-testid="result-question">
      <div className="text-sm font-medium">{q.question}</div>
      <div className="text-xs text-muted-foreground">{q.answered} answered</div>

      {q.enps && (
        <div className="flex items-center gap-4">
          <div className={`font-display text-3xl ${enpsBand(q.enps.score) === "positive" ? "text-emerald" : enpsBand(q.enps.score) === "negative" ? "text-danger" : "text-warning"}`}>
            {q.enps.score > 0 ? "+" : ""}{q.enps.score}
          </div>
          <div className="text-xs text-muted-foreground">
            eNPS · {q.enps.promoters} promoters · {q.enps.passives} passives · {q.enps.detractors} detractors
          </div>
        </div>
      )}

      {q.distribution && (
        <div className="space-y-1.5">
          {q.average != null && <div className="text-xs">Average <span className="font-medium">{q.average}</span> (scale {q.min}–{q.max})</div>}
          {q.distribution.map((d) => {
            const maxCount = Math.max(...q.distribution!.map((x) => x.count), 0);
            return (
              <div key={d.value} className="flex items-center gap-2 text-xs">
                <span className="w-5 text-right text-muted-foreground">{d.value}</span>
                <div className="flex-1 h-2 rounded-full bg-secondary overflow-hidden">
                  <div className="h-full bg-teal-grad" style={{ width: `${barWidth(d.count, maxCount)}%` }} />
                </div>
                <span className="w-6 text-muted-foreground">{d.count}</span>
              </div>
            );
          })}
        </div>
      )}

      {q.options && (
        <div className="space-y-1.5">
          {q.options.map((o) => {
            const maxCount = Math.max(...q.options!.map((x) => x.count), 0);
            return (
              <div key={o.option} className="flex items-center gap-2 text-xs">
                <span className="w-28 truncate">{o.option}</span>
                <div className="flex-1 h-2 rounded-full bg-secondary overflow-hidden">
                  <div className="h-full bg-teal-grad" style={{ width: `${barWidth(o.count, maxCount)}%` }} />
                </div>
                <span className="w-6 text-muted-foreground">{o.count}</span>
              </div>
            );
          })}
        </div>
      )}

      {q.texts && (
        q.texts.length === 0 ? (
          <div className="text-xs text-muted-foreground">No written comments.</div>
        ) : (
          <ul className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
            {q.texts.map((t, i) => (
              <li key={i} className="rounded-lg bg-secondary/60 px-3 py-2 text-sm">{t}</li>
            ))}
          </ul>
        )
      )}
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { listHrSurveys, listMySurveys, setSurveyActive, deleteSurvey, type HrSurveyRow, type MySurveyRow } from "@/lib/api/surveys";
import { formatPercent } from "@/lib/survey-builder";
import { Plus, Sparkles, MessageSquarePlus, BarChart3, CheckCircle2, EyeOff } from "lucide-react";
import { useChat } from "@/contexts/ChatContext";
import { useAuth } from "@/contexts/AuthContext";
import { toast } from "sonner";
import { SurveyResponseDialog } from "@/components/SurveyResponseDialog";
import { SurveyBuilderDialog } from "@/components/surveys/SurveyBuilderDialog";
import { SurveyResultsDialog } from "@/components/surveys/SurveyResultsDialog";

const SENTIMENT_LABEL: Record<string, string> = {
  positive: "Positive",
  neutral: "Neutral",
  watch: "Watch",
  at_risk: "At risk",
  no_data: "No answers yet",
};

const STATUS_STYLE: Record<string, string> = {
  live: "bg-emerald-soft text-emerald",
  closed: "bg-secondary text-muted-foreground",
  draft: "bg-warning-soft text-warning",
};

export default function Surveys() {
  const { open, send } = useChat();
  const { session } = useAuth();
  const isHr = session?.role === "hr" || session?.role === "admin";
  const [hrRows, setHrRows] = useState<HrSurveyRow[] | null>(null);
  const [myRows, setMyRows] = useState<MySurveyRow[] | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [building, setBuilding] = useState(false);
  const [resultsFor, setResultsFor] = useState<string | null>(null);
  const [respondingTo, setRespondingTo] = useState<string | null>(null);
  const [searchParams, setSearchParams] = useSearchParams();

  const load = useCallback(() => {
    const p = isHr ? listHrSurveys().then(setHrRows) : listMySurveys().then(setMyRows);
    void p.finally(() => setLoaded(true));
  }, [isHr]);

  useEffect(() => {
    load();
  }, [load]);

  // Deep link: /surveys?survey=<id> opens the fillable survey directly (lifecycle nudge CTA).
  useEffect(() => {
    const id = searchParams.get("survey");
    if (id) setRespondingTo(id);
  }, [searchParams]);

  const closeResponder = () => {
    setRespondingTo(null);
    if (searchParams.has("survey")) {
      searchParams.delete("survey");
      setSearchParams(searchParams, { replace: true });
    }
  };

  const toggleActive = async (row: HrSurveyRow) => {
    const publish = row.status !== "live";
    if (!publish && !window.confirm("Close this survey? People will no longer be able to respond.")) return;
    const ok = await setSurveyActive(row.id, publish);
    if (!ok) return toast.error("Could not update the survey.");
    toast.success(publish ? "Survey published." : "Survey closed.");
    load();
  };

  const remove = async (row: HrSurveyRow) => {
    if (!window.confirm(`Delete "${row.title}" and all of its responses? This cannot be undone.`)) return;
    const ok = await deleteSurvey(row.id);
    if (!ok) return toast.error("Could not delete the survey.");
    toast.success("Survey deleted.");
    load();
  };

  const empty = loaded && (isHr ? (hrRows ?? []).length === 0 : (myRows ?? []).length === 0);

  return (
    <AppLayout
      title="Surveys"
      subtitle="Pulse, eNPS, and check-ins — running quietly in chat"
      topbarAction={
        isHr ? (
          <button
            onClick={() => setBuilding(true)}
            className="hidden md:inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-ink text-primary-foreground text-sm"
          >
            <Plus className="size-4" /> New survey
          </button>
        ) : (
          <button
            onClick={() => {
              open();
              void send("Help me design a new pulse survey");
            }}
            className="hidden md:inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-ink text-primary-foreground text-sm"
          >
            <Plus className="size-4" /> Ask MARK
          </button>
        )
      }
    >
      <div className="px-6 lg:px-10 py-8 max-w-6xl">
        <div className="rounded-2xl bg-ink text-primary-foreground p-6 relative overflow-hidden mb-8">
          <div className="absolute inset-0 bg-aurora opacity-60" />
          <div className="relative flex items-start gap-4">
            <div className="size-10 rounded-xl bg-teal-grad grid place-items-center"><Sparkles className="size-5" /></div>
            <div className="flex-1">
              <div className="text-xs uppercase tracking-[0.18em] text-primary-foreground/60">
                {isHr ? "Survey studio" : "Your voice"}
              </div>
              <h3 className="font-display text-2xl mt-1">
                {isHr ? "Ask, listen, and act on what people say." : "Short surveys that shape how work feels."}
              </h3>
              <p className="mt-2 text-sm text-primary-foreground/70">
                {isHr
                  ? "Results appear once 5 or more people respond, so small groups can never be identified."
                  : "Anonymous surveys never reveal who you are. HR only sees combined results."}
              </p>
            </div>
            {isHr && (
              <button
                onClick={() => setBuilding(true)}
                className="md:hidden inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white/10 text-sm"
              >
                <Plus className="size-4" /> New
              </button>
            )}
          </div>
        </div>

        {!loaded && <div className="text-sm text-muted-foreground" role="status">Loading surveys…</div>}

        <div className="grid md:grid-cols-2 gap-4">
          {isHr && (hrRows ?? []).map((s) => {
            const pct = s.invited ? Math.min(100, Math.round((s.responses / s.invited) * 100)) : 0;
            return (
              <div key={s.id} className="rounded-2xl border border-border bg-card p-6" data-testid="survey-card">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-medium truncate">{s.title}</div>
                    <div className="text-xs text-muted-foreground mt-0.5 flex items-center gap-2">
                      All employees · {s.questionCount} question{s.questionCount === 1 ? "" : "s"}
                      {s.anonymous && <span className="inline-flex items-center gap-1"><EyeOff className="size-3" /> anonymous allowed</span>}
                    </div>
                  </div>
                  <span className={`text-[11px] px-2 py-0.5 rounded-md font-medium ${STATUS_STYLE[s.status]}`}>{s.status}</span>
                </div>

                <div className="mt-5 flex items-end justify-between">
                  <div>
                    <div className="font-display text-3xl tracking-tight">{s.status === "draft" ? "—" : formatPercent(s.responses, s.invited)}</div>
                    <div className="text-xs text-muted-foreground">
                      {s.status === "draft" ? "Not published yet" : `${s.responses} of ${s.invited} responded`}
                    </div>
                  </div>
                  {s.status !== "draft" && (
                    <span className="text-xs px-2 py-1 rounded-md bg-secondary text-muted-foreground">
                      {SENTIMENT_LABEL[s.sentiment] ?? s.sentiment}
                    </span>
                  )}
                </div>

                <div className="mt-3 h-1.5 rounded-full bg-secondary overflow-hidden">
                  <div className="h-full bg-teal-grad" style={{ width: `${pct}%` }} />
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-medium">
                  {s.status !== "draft" && (
                    <button type="button" onClick={() => setResultsFor(s.id)} className="inline-flex items-center gap-1.5 hover:text-accent transition">
                      <BarChart3 className="size-3.5" /> View results
                    </button>
                  )}
                  {s.status === "live" && (
                    <button type="button" onClick={() => setRespondingTo(s.id)} className="inline-flex items-center gap-1.5 hover:text-accent transition">
                      <MessageSquarePlus className="size-3.5" /> Respond
                    </button>
                  )}
                  <button type="button" onClick={() => void toggleActive(s)} className="hover:text-accent transition">
                    {s.status === "live" ? "Close survey" : s.status === "draft" ? "Publish" : "Reopen"}
                  </button>
                  <button type="button" onClick={() => void remove(s)} className="text-danger hover:underline ml-auto">Delete</button>
                </div>
              </div>
            );
          })}

          {!isHr && (myRows ?? []).map((s) => (
            <div key={s.id} className="rounded-2xl border border-border bg-card p-6" data-testid="survey-card">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-medium">{s.title}</div>
                  {s.description && <div className="text-sm text-muted-foreground mt-1">{s.description}</div>}
                  <div className="text-xs text-muted-foreground mt-2 flex items-center gap-2">
                    {s.questionCount} question{s.questionCount === 1 ? "" : "s"}
                    {s.anonymous && <span className="inline-flex items-center gap-1"><EyeOff className="size-3" /> you can answer anonymously</span>}
                  </div>
                </div>
                {s.answered ? (
                  <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-md font-medium bg-emerald-soft text-emerald">
                    <CheckCircle2 className="size-3" /> Answered
                  </span>
                ) : (
                  <span className="text-[11px] px-2 py-0.5 rounded-md font-medium bg-warning-soft text-warning">Waiting for you</span>
                )}
              </div>
              {!s.answered && (
                <button
                  type="button"
                  onClick={() => setRespondingTo(s.id)}
                  className="mt-4 inline-flex items-center gap-1.5 text-xs text-foreground font-medium hover:text-accent transition"
                >
                  <MessageSquarePlus className="size-3.5" /> Take the survey
                </button>
              )}
            </div>
          ))}

          {empty && (
            <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-sm text-muted-foreground md:col-span-2 text-center">
              {isHr ? (
                <>
                  No surveys yet. Create your first pulse or eNPS survey to start listening.
                  <div className="mt-3">
                    <button onClick={() => setBuilding(true)} className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-ink text-primary-foreground text-sm">
                      <Plus className="size-4" /> New survey
                    </button>
                  </div>
                </>
              ) : (
                "Nothing to answer right now. When HR publishes a survey it will show up here."
              )}
            </div>
          )}
        </div>
      </div>

      <SurveyResponseDialog surveyId={respondingTo} onClose={closeResponder} onSubmitted={load} />
      <SurveyBuilderDialog open={building} onClose={() => setBuilding(false)} onSaved={load} />
      <SurveyResultsDialog surveyId={resultsFor} onClose={() => setResultsFor(null)} />
    </AppLayout>
  );
}

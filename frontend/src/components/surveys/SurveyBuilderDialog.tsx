import { useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { saveSurvey } from "@/lib/api/surveys";
import {
  MAX_QUESTIONS,
  QUESTION_KIND_LABELS,
  buildQuestionPayload,
  newBuilderQuestion,
  validateBuilder,
  type BuilderQuestion,
  type BuilderQuestionKind,
} from "@/lib/survey-builder";

interface Props {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
}

export function SurveyBuilderDialog({ open, onClose, onSaved }: Props) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [anonymous, setAnonymous] = useState(true);
  const [questions, setQuestions] = useState<BuilderQuestion[]>([newBuilderQuestion("nps")]);
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setTitle("");
    setDescription("");
    setAnonymous(true);
    setQuestions([newBuilderQuestion("nps")]);
  };

  const patch = (key: string, change: Partial<BuilderQuestion>) =>
    setQuestions((qs) => qs.map((q) => (q.key === key ? { ...q, ...change } : q)));

  const move = (index: number, delta: -1 | 1) =>
    setQuestions((qs) => {
      const next = [...qs];
      const target = index + delta;
      if (target < 0 || target >= next.length) return qs;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });

  const submit = async (publish: boolean) => {
    const errors = validateBuilder(title, questions);
    if (errors.length) {
      toast.error(errors[0]);
      return;
    }
    setBusy(true);
    const id = await saveSurvey({
      title,
      description,
      anonymous,
      questions: buildQuestionPayload(questions),
      publish,
    });
    setBusy(false);
    if (!id) {
      toast.error("Could not save the survey.");
      return;
    }
    toast.success(publish ? "Survey published." : "Draft saved.");
    reset();
    onSaved();
    onClose();
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent className="max-w-2xl max-h-[88vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>New survey</DialogTitle>
          <DialogDescription>Build a pulse or eNPS survey. Save a draft to finish later, or publish it to everyone.</DialogDescription>
        </DialogHeader>

        <div className="space-y-5 py-1">
          <div className="space-y-2">
            <Label htmlFor="survey-title">Title</Label>
            <Input id="survey-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Q4 team pulse" maxLength={255} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="survey-desc">Description (optional)</Label>
            <Textarea id="survey-desc" value={description} onChange={(e) => setDescription(e.target.value)} rows={2} maxLength={2000} />
          </div>

          <div className="flex items-center justify-between gap-4 rounded-xl border border-border p-3">
            <div>
              <div className="text-sm font-medium">Allow anonymous answers</div>
              <div className="text-xs text-muted-foreground">
                Respondents can hide their identity. Results are only shown once 5 or more people have answered.
              </div>
            </div>
            <Switch checked={anonymous} onCheckedChange={setAnonymous} aria-label="Allow anonymous answers" />
          </div>

          <div className="rounded-xl border border-border bg-secondary/40 p-3 text-xs text-muted-foreground">
            Audience: <span className="font-medium text-foreground">All employees</span> — surveys go to every active employee and manager.
          </div>

          <div className="space-y-3">
            {questions.map((q, i) => (
              <div key={q.key} className="rounded-xl border border-border p-3 space-y-3" data-testid="builder-question">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-muted-foreground w-5">{i + 1}.</span>
                  <select
                    value={q.kind}
                    onChange={(e) => {
                      const kind = e.target.value as BuilderQuestionKind;
                      patch(q.key, { kind, options: kind === "choice" && q.options.length < 2 ? ["", ""] : q.options });
                    }}
                    aria-label={`Question ${i + 1} type`}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    {(Object.keys(QUESTION_KIND_LABELS) as BuilderQuestionKind[]).map((k) => (
                      <option key={k} value={k}>{QUESTION_KIND_LABELS[k]}</option>
                    ))}
                  </select>
                  <label className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
                    <input type="checkbox" checked={q.required} onChange={(e) => patch(q.key, { required: e.target.checked })} />
                    Required
                  </label>
                  <button type="button" onClick={() => move(i, -1)} disabled={i === 0} aria-label="Move up" className="p-1 rounded hover:bg-secondary disabled:opacity-30"><ArrowUp className="size-4" /></button>
                  <button type="button" onClick={() => move(i, 1)} disabled={i === questions.length - 1} aria-label="Move down" className="p-1 rounded hover:bg-secondary disabled:opacity-30"><ArrowDown className="size-4" /></button>
                  <button type="button" onClick={() => setQuestions((qs) => qs.filter((x) => x.key !== q.key))} aria-label="Remove question" className="p-1 rounded hover:bg-secondary text-danger"><Trash2 className="size-4" /></button>
                </div>
                <Input
                  value={q.text}
                  onChange={(e) => patch(q.key, { text: e.target.value })}
                  placeholder={q.kind === "nps" ? "How likely are you to recommend working here? (0–10)" : "Question text"}
                  aria-label={`Question ${i + 1} text`}
                />
                {q.kind === "choice" && (
                  <div className="space-y-2 pl-5">
                    {q.options.map((opt, oi) => (
                      <div key={oi} className="flex items-center gap-2">
                        <Input
                          value={opt}
                          onChange={(e) => patch(q.key, { options: q.options.map((o, j) => (j === oi ? e.target.value : o)) })}
                          placeholder={`Option ${oi + 1}`}
                          aria-label={`Question ${i + 1} option ${oi + 1}`}
                        />
                        {q.options.length > 2 && (
                          <button type="button" aria-label="Remove option" onClick={() => patch(q.key, { options: q.options.filter((_, j) => j !== oi) })} className="p-1 rounded hover:bg-secondary">
                            <Trash2 className="size-3.5" />
                          </button>
                        )}
                      </div>
                    ))}
                    {q.options.length < 10 && (
                      <button type="button" onClick={() => patch(q.key, { options: [...q.options, ""] })} className="text-xs text-accent hover:underline">+ Add option</button>
                    )}
                  </div>
                )}
              </div>
            ))}
            {questions.length < MAX_QUESTIONS && (
              <Button type="button" variant="outline" size="sm" onClick={() => setQuestions((qs) => [...qs, newBuilderQuestion("rating")])}>
                <Plus className="size-4 mr-1" /> Add question
              </Button>
            )}
          </div>
        </div>

        <DialogFooter className="gap-2 sm:gap-2">
          <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
          <Button variant="outline" onClick={() => void submit(false)} disabled={busy}>Save draft</Button>
          <Button onClick={() => void submit(true)} disabled={busy}>{busy ? "Saving…" : "Publish"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

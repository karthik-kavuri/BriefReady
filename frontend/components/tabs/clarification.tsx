"use client";

import * as React from "react";
import {
  ArrowDownRight,
  ArrowUpRight,
  Check,
  ChevronsDownUp,
  ChevronsUpDown,
  CircleCheck,
  Copy,
  Minus,
  Plus,
  Send,
  Star,
  Trash2,
  TriangleAlert,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Conflict, Project, Question, ScopeChange } from "@/lib/types";
import { cn, timeAgo } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Input,
  SectionLabel,
  Textarea,
} from "@/components/ui/primitives";
import {
  EmptyState,
  Evidence,
  Expandable,
  SearchField,
} from "@/components/bits";
import { useToast } from "@/components/ui/toast";

const fieldGroups: Record<string, string> = {
  admin_scope: "Admin dashboard",
  admin_access: "Admin dashboard",
  payment_gateway: "Online payments",
  refund_workflow: "Online payments",
  failed_payments: "Online payments",
  catalogue_upload: "Product catalogue",
  product_variants: "Product catalogue",
  notification_channels: "Notifications",
  notification_events: "Notifications",
  mobile_platform: "Mobile support",
  mobile_testing: "Mobile support",
};

export function ClarificationTab({
  project,
  onChange,
}: {
  project: Project;
  onChange: (p: Project) => void;
}) {
  const { push } = useToast();
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [scopeQuery, setScopeQuery] = React.useState("");
  const [open, setOpen] = React.useState<Record<string, boolean>>({});
  const [adding, setAdding] = React.useState(false);
  const [newQuestion, setNewQuestion] = React.useState("");
  const [newPriority, setNewPriority] = React.useState(3);

  const openConflicts = project.conflicts.filter((c) => c.status === "open");
  const pendingChanges = project.scope_changes.filter(
    (c) =>
      ["pending", "later"].includes(c.decision) &&
      [c.feature_name, c.quote, c.description]
        .join(" ")
        .toLowerCase()
        .includes(scopeQuery.toLowerCase()),
  );
  const requirements = new Map(project.requirements.map((r) => [r.id, r]));
  const linkedRequirement = (q: Question) => q.requirement_id ? requirements.get(q.requirement_id) : undefined;
  const groupFor = (q: Question) => {
    const requirement = linkedRequirement(q);
    return fieldGroups[q.field] ??
      (requirement?.field === "feature" ? requirement.title : "Project-wide questions");
  };
  const questions = project.questions
    .filter(
      (q) =>
        !q.dismissed && (statusFilter === "all" || q.status === statusFilter),
    )
    .filter((q) => {
      const s = query.trim().toLowerCase();
      if (!s) return true;
      return [q.text, q.answer, q.answer_quote, q.field, q.code, groupFor(q)]
        .join(" ")
        .toLowerCase()
        .includes(s);
    })
    .sort((a, b) => {
      if (a.status !== b.status) return a.status === "open" ? -1 : 1;
      return b.priority - a.priority;
    });

  const groups = new Map<string, Question[]>();
  for (const q of questions) {
    const name = groupFor(q);
    const group = groups.get(name);
    if (group) group.push(q);
    else groups.set(name, [q]);
  }

  const unanswered = project.questions.filter(
    (q) => q.status === "open" && !q.dismissed,
  ).sort((a, b) => b.priority - a.priority);
  const answered = project.questions.filter((q) => q.status === "answered");

  const submitResponse = async () => {
    if (text.trim().length < 4) return;
    setBusy(true);
    try {
      const res = await api.addResponse(project.id, text.trim());
      onChange(res.project);
      setText("");
      const bits = [
        res.answered.length ? `${res.answered.length} answered` : null,
        res.scope_changes.length
          ? `${res.scope_changes.length} scope change${res.scope_changes.length > 1 ? "s" : ""}`
          : null,
        res.conflicts.length
          ? `${res.conflicts.length} conflict${res.conflicts.length > 1 ? "s" : ""}`
          : null,
        res.new_questions.length
          ? `${res.new_questions.length} new question${res.new_questions.length > 1 ? "s" : ""}`
          : null,
      ].filter(Boolean);
      push({
        title: bits.length ? bits.join(" · ") : "Response saved",
        description:
          res.ai_status === "failed"
            ? "The AI provider did not respond; the deterministic engine matched this reply."
            : "Nothing is applied to the agreed scope without your decision.",
        tone: res.conflicts.length ? "info" : "success",
      });
    } catch (e) {
      push({
        title: "Could not process the response",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  };

  const copyUnanswered = async () => {
    if (!unanswered.length) return;
    const body = unanswered.map((q, i) => `${i + 1}. ${q.text}`).join("\n\n");
    const ok = await navigator.clipboard
      .writeText(body)
      .then(() => true)
      .catch(() => false);
    push(
      ok
        ? {
            title: `${unanswered.length} questions copied`,
            description: "Paste them into your existing chat or email.",
            tone: "success",
          }
        : { title: "Clipboard blocked by the browser", tone: "error" },
    );
  };

  return (
    <div className="page-enter space-y-5">
      {/* ---------------------------------------------------------- response input */}
      <Card className="overflow-hidden border-[#d9dff2] bg-[#f5f7ff]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <div className="flex items-center gap-2">
            <SectionLabel>Paste the client&rsquo;s reply</SectionLabel>
            <Badge tone="accent">Answers matched with evidence</Badge>
          </div>
          <span className="mono text-[12px] text-faint">
            {project.responses.length} responses stored
          </span>
        </div>
        <div className="p-4">
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={8000}
            disabled={busy}
            rows={3}
            placeholder={
              "Paste exactly what the client sent, for example:\n“Budget is INR 40,000. Use Razorpay. I need it live within 30 days. I'll send the photos and host it.”"
            }
            className="bg-bg/60 text-[14px]"
            aria-label="New client response"
          />
          {busy && <p role="status" className="mt-2 text-sm text-info">Reviewing the reply and checking evidence for answers and scope changes…</p>}
          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              loading={busy}
              onClick={submitResponse}
              disabled={text.trim().length < 4}
            >
              <Send className="h-3.5 w-3.5" /> Process response
            </Button>
            <p className="text-[12px] leading-relaxed text-faint">
              New scope requests are never applied automatically — each one
              needs your Yes, No or Review later.
            </p>
          </div>
        </div>
      </Card>

      {/* --------------------------------------------------------------- conflicts */}
      {openConflicts.length > 0 ? (
        <section aria-labelledby="conflicts">
          <div className="mb-1.5 flex items-center gap-2">
            <TriangleAlert className="h-3.5 w-3.5 text-warn" />
            <h3 id="conflicts" className="text-[13px] font-medium text-ink">
              Contradictions to resolve
            </h3>
            <span className="mono text-[12px] text-faint">
              {openConflicts.length}
            </span>
          </div>
          <div className="space-y-2">
            {openConflicts.map((c) => (
              <ConflictCard
                key={c.id}
                conflict={c}
                projectId={project.id}
                onDone={onChange}
              />
            ))}
          </div>
        </section>
      ) : null}

      {/* ----------------------------------------------------------- scope changes */}
      {project.scope_changes.some((c) =>
        ["pending", "later"].includes(c.decision),
      ) ? (
        <section aria-labelledby="scope">
          <SearchField
            value={scopeQuery}
            onChange={setScopeQuery}
            placeholder="Search scope changes"
            className="mb-3 max-w-sm"
          />
          <div className="mb-1.5 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ArrowUpRight className="h-3.5 w-3.5 text-accent" />
              <h3 id="scope" className="text-[13px] font-medium text-ink">
                Proposed scope changes
              </h3>
              <span className="mono text-[12px] text-faint">
                {pendingChanges.length}
              </span>
            </div>
            <span className="text-[12px] text-faint">
              Decide each independently
            </span>
          </div>
          <div className="space-y-2">
            {pendingChanges.map((c) => (
              <ScopeChangeCard key={c.id} change={c} onDone={onChange} />
            ))}
          </div>
        </section>
      ) : null}

      {/* -------------------------------------------------------------- questions */}
      <section aria-labelledby="questions">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2">
            <h3 id="questions" className="text-[13px] font-medium text-ink">
              Questions checklist
            </h3>
            <Badge tone={unanswered.length ? "warn" : "accent"}>
              {unanswered.length} open · {answered.length} answered
            </Badge>
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-1.5">
            <select
              aria-label="Filter clarification status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
            >
              <option value="all">All questions</option>
              <option value="open">Unresolved</option>
              <option value="answered">Answered</option>
            </select>
            <SearchField
              value={query}
              onChange={setQuery}
              placeholder="Search questions"
              className="w-44"
            />
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setAdding((a) => !a)}
            >
              <Plus className="h-3.5 w-3.5" /> Add
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                const next: Record<string, boolean> = {};
                questions.forEach((q) => (next[q.id] = true));
                setOpen(next);
              }}
            >
              <ChevronsUpDown className="h-3.5 w-3.5" /> Expand
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setOpen({})}>
              <ChevronsDownUp className="h-3.5 w-3.5" /> Collapse
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={copyUnanswered}
              disabled={!unanswered.length}
            >
              <Copy className="h-3.5 w-3.5" /> Copy unanswered
            </Button>
          </div>
        </div>

        {adding ? (
          <Card className="mb-2 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <Input
                autoFocus
                value={newQuestion}
                onChange={(e) => setNewQuestion(e.target.value)}
                placeholder="Ask the client something specific…"
                className="min-w-[200px] flex-1"
              />
              <div
                className="flex items-center gap-0.5 rounded-md border border-line px-1.5 py-1"
                role="group"
                aria-label="Question priority"
                title={`Priority ${newPriority} of 5`}
              >
                <span className="mr-1 text-[12px] text-faint">Priority</span>
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setNewPriority(n)}
                    className="rounded-lg p-1.5 text-line-strong transition-colors hover:text-warn"
                    aria-label={`Set priority ${n}`}
                    aria-pressed={newPriority === n}
                  >
                    <Star
                      className={cn(
                        "h-3.5 w-3.5",
                        n <= newPriority && "fill-warn/70 text-warn/70",
                      )}
                    />
                  </button>
                ))}
              </div>
              <Button
                size="sm"
                variant="primary"
                disabled={newQuestion.trim().length < 5}
                onClick={async () => {
                  try {
                    await api.addQuestion(project.id, {
                      text: newQuestion.trim(),
                      field: "general",
                      priority: newPriority,
                    });
                    const fresh = await api.getProject(project.id);
                    onChange(fresh);
                    setNewQuestion("");
                    setNewPriority(3);
                    setAdding(false);
                    push({ title: "Question added", tone: "success" });
                  } catch {
                    push({ title: "Could not add question", tone: "error" });
                  }
                }}
              >
                Add question
              </Button>
            </div>
          </Card>
        ) : null}

        {questions.length === 0 ? (
          <EmptyState
            icon={CircleCheck}
            title={
              query ? "No questions match that search" : "No questions in this view"
            }
            description={
              query
                ? "Try a different term."
                : "Try a different status or add a question."
            }
          />
        ) : (
          <div className="space-y-4">
            {[...groups].map(([name, items]) => (
              <section key={name} aria-label={name} className="rounded-xl border border-line bg-bg/40 p-3 sm:p-4">
                <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <h4 className="text-sm font-semibold text-ink">{name}</h4>
                  <span className="text-xs text-muted">
                    {items.filter((q) => q.status === "open").length} waiting · {items.filter((q) => q.status === "answered").length} answered
                  </span>
                </div>
                <div className="space-y-1.5">
                  {items.map((q) => (
                    <QuestionCard
                      key={q.id}
                      q={q}
                      sourceQuote={linkedRequirement(q)?.quote}
                      open={!!open[q.id]}
                      onToggle={() => setOpen((o) => ({ ...o, [q.id]: !o[q.id] }))}
                      projectId={project.id}
                      onDone={onChange}
                    />
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ conflict */

function ConflictCard({
  conflict,
  projectId,
  onDone,
}: {
  conflict: Conflict;
  projectId: string;
  onDone: (p: Project) => void;
}) {
  const { push } = useToast();
  const [busy, setBusy] = React.useState<string | null>(null);

  const resolve = async (choice: "keep_previous" | "accept_new" | "later") => {
    setBusy(choice);
    try {
      await api.resolveConflict(conflict.id, choice);
      const fresh = await api.getProject(projectId);
      onDone(fresh);
      push({
        title: choice === "later" ? "Left unresolved" : "Conflict resolved",
        description:
          choice === "accept_new"
            ? "The new value is now the working fact."
            : undefined,
        tone: "success",
      });
    } catch (e) {
      push({
        title: "Could not resolve",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card className="border-[#eac9d5] bg-[#fff4f7] p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="warn">{conflict.field.replace(/_/g, " ")}</Badge>
        <span className="text-[13px] text-muted">
          Two different answers from the client
        </span>
        <span className="ml-auto mono text-[12px] text-faint">
          {timeAgo(conflict.created_at)}
        </span>
      </div>

      <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
        <div className="rounded-lg border border-line bg-bg/40 p-2.5">
          <p className="text-[12px] uppercase tracking-wider text-faint">
            Previously confirmed
          </p>
          <p className="mono mt-1 text-[14px] text-ink">
            {conflict.previous_value}
          </p>
          {conflict.previous_quote ? (
            <Evidence
              quote={conflict.previous_quote}
              className="mt-1.5 block"
            />
          ) : null}
        </div>
        <div className="rounded-lg border border-warn/25 bg-warn/[0.05] p-2.5">
          <p className="text-[12px] uppercase tracking-wider text-warn/80">
            New message says
          </p>
          <p className="mono mt-1 text-[14px] text-ink">{conflict.new_value}</p>
          {conflict.new_quote ? (
            <Evidence quote={conflict.new_quote} className="mt-1.5 block" />
          ) : null}
        </div>
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
        <Button
          size="sm"
          variant="secondary"
          loading={busy === "keep_previous"}
          onClick={() => resolve("keep_previous")}
        >
          <Check className="h-3 w-3" /> Keep previous
        </Button>
        <Button
          size="sm"
          variant="secondary"
          loading={busy === "accept_new"}
          onClick={() => resolve("accept_new")}
        >
          <ArrowDownRight className="h-3 w-3" /> Accept new
        </Button>
        <Button
          size="sm"
          variant="ghost"
          loading={busy === "later"}
          onClick={() => resolve("later")}
        >
          Decide later
        </Button>
        <span className="ml-auto text-[12px] text-faint">
          Nothing is overwritten until you choose.
        </span>
      </div>
    </Card>
  );
}

/* --------------------------------------------------------------- scope change */

function ScopeChangeCard({
  change,
  onDone,
}: {
  change: ScopeChange;
  onDone: (p: Project) => void;
}) {
  const { push } = useToast();
  const [busy, setBusy] = React.useState<string | null>(null);
  const isAdd = change.change_type === "add";
  const isModify = change.change_type === "modify";

  const decide = async (decision: "yes" | "no" | "later") => {
    setBusy(decision);
    try {
      const res = await api.decideScope(change.id, decision);
      onDone(res.project);
      push({
        title:
          decision === "yes"
            ? `${change.feature_name} ${isModify ? "scope updated" : isAdd ? "added to scope" : "removed from scope"}`
            : decision === "no"
              ? `${change.feature_name} rejected`
              : "Kept for review",
        description:
          decision === "later" ? "The working scope is unchanged." : undefined,
        tone: decision === "yes" ? "success" : "info",
      });
    } catch (e) {
      push({
        title: "Could not record the decision",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card className="border-[#ddd4ee] bg-[#f8f5fc] p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={isAdd ? "accent" : "danger"}>
          {isAdd ? <Plus className="h-3 w-3" /> : <Minus className="h-3 w-3" />}
          {isModify ? "Modification" : isAdd ? "Addition" : "Removal"}
        </Badge>
        <span className="text-[14px] font-medium text-ink">
          {change.feature_name}
        </span>
        {change.decision === "later" && (
          <Badge tone="info">Deferred for review</Badge>
        )}
        {change.price_impact_paise ? (
          <span
            className={cn(
              "mono text-[12px]",
              change.price_impact_paise > 0 ? "text-warn" : "text-accent",
            )}
          >
            {change.price_impact_paise > 0 ? "+" : "−"}
            {change.price_impact_label}
          </span>
        ) : null}
        <span className="ml-auto mono text-[12px] text-faint">
          {timeAgo(change.created_at)}
        </span>
      </div>

      <div className="mt-2 grid gap-2 text-[13px] sm:grid-cols-2">
        <div>
          <p className="text-[12px] uppercase tracking-wider text-faint">
            Current scope
          </p>
          <p className="mt-0.5 text-muted">{change.previous_scope}</p>
        </div>
        <div>
          <p className="text-[12px] uppercase tracking-wider text-faint">
            Proposed
          </p>
          <p className="mt-0.5 text-ink">{change.proposed_scope}</p>
        </div>
      </div>

      {change.quote ? (
        <Evidence quote={change.quote} className="mt-2 block" />
      ) : null}
      <p className="mt-2 text-[12px] leading-relaxed text-faint">
        {change.description}
      </p>

      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
        <Button
          size="sm"
          variant="primary"
          loading={busy === "yes"}
          onClick={() => decide("yes")}
        >
          <Check className="h-3 w-3" /> Yes, accept
        </Button>
        <Button
          size="sm"
          variant="secondary"
          loading={busy === "no"}
          onClick={() => decide("no")}
        >
          <X className="h-3 w-3" /> No, reject
        </Button>
        <Button
          size="sm"
          variant="ghost"
          loading={busy === "later"}
          onClick={() => decide("later")}
        >
          Review later
        </Button>
        <span className="ml-auto text-[12px] text-faint">
          Accepting updates scope, costs and the brief.
        </span>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------ question */

function QuestionCard({
  q,
  sourceQuote,
  open,
  onToggle,
  projectId,
  onDone,
}: {
  q: Question;
  sourceQuote?: string;
  open: boolean;
  onToggle: () => void;
  projectId: string;
  onDone: (p: Project) => void;
}) {
  const { push } = useToast();
  const [text, setText] = React.useState(q.text);
  const [editing, setEditing] = React.useState(false);
  const [answerDraft, setAnswerDraft] = React.useState(q.answer);
  const [answering, setAnswering] = React.useState(false);
  const [saving, setSaving] = React.useState(false);

  React.useEffect(() => {
    setText(q.text);
    setAnswerDraft(q.answer);
  }, [q.text, q.answer]);

  const patch = async (payload: Record<string, unknown>, message: string) => {
    try {
      const res = (await api.updateQuestion(q.id, payload)) as {
        revalidated?: boolean;
      };
      const fresh = await api.getProject(projectId);
      onDone(fresh);
      push({
        title: message,
        description: res?.revalidated
          ? "The previous answer was cleared because the question changed materially."
          : undefined,
        tone: res?.revalidated ? "info" : "success",
      });
    } catch (e) {
      push({
        title: "Could not update the question",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    }
  };

  return (
    <Expandable
      open={open}
      onToggle={onToggle}
      className={q.status === "answered" ? "opacity-95" : undefined}
      summary={
        <div className="flex items-start gap-2.5">
          <span
            className={cn(
              "mono mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border text-[12px]",
              q.status === "answered"
                ? "border-accent/30 bg-accent/10 text-accent"
                : "border-line bg-bg text-faint",
            )}
            aria-hidden
          >
            {q.status === "answered" ? <Check className="h-3 w-3" /> : q.code}
          </span>
          <div className="min-w-0 flex-1">
            <p
              className={cn(
                "text-[13px] leading-snug",
                q.status === "answered" ? "text-muted" : "text-ink",
              )}
            >
              {q.text}
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
              <span
                className="flex items-center gap-0.5"
                aria-label={`Priority ${q.priority} of 5`}
              >
                {[1, 2, 3, 4, 5].map((n) => (
                  <Star
                    key={n}
                    className={cn(
                      "h-2.5 w-2.5",
                      n <= q.priority
                        ? "fill-warn/70 text-warn/70"
                        : "text-line-strong",
                    )}
                  />
                ))}
              </span>
              {q.status === "answered" ? (
                <Badge tone="accent">{q.answer || "Answered"}</Badge>
              ) : (
                <Badge tone="info">Waiting</Badge>
              )}
            </div>
          </div>
        </div>
      }
    >
      <div className="space-y-2.5">
        {sourceQuote && <Evidence quote={sourceQuote} className="block" />}
        {q.answer ? (
          <div className="rounded-lg border border-accent/20 bg-accent/[0.04] p-2.5">
            <p className="text-[12px] uppercase tracking-wider text-accent/80">
              {q.answer_quote || q.answer_response_id
                ? "Client answer"
                : "Manual answer"}
            </p>
            <p className="mt-1 text-[13px] text-ink">{q.answer}</p>
            {q.answer_quote ? (
              <Evidence quote={q.answer_quote} className="mt-1.5 block" />
            ) : null}
          </div>
        ) : null}

        {answering ? (
          <div className="space-y-2 rounded-lg border border-line bg-bg/40 p-2.5">
            <Textarea
              autoFocus
              value={answerDraft}
              onChange={(e) => setAnswerDraft(e.target.value)}
              rows={2}
              placeholder="Type the answer to this question…"
              className="text-xs"
              aria-label="Manual answer"
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="primary"
                loading={saving}
                disabled={!answerDraft.trim()}
                onClick={async () => {
                  setSaving(true);
                  await patch({ answer: answerDraft.trim() }, "Answer saved");
                  setSaving(false);
                  setAnswering(false);
                }}
              >
                Save answer
              </Button>
              {q.status === "answered" ? (
                <Button
                  size="sm"
                  variant="ghost"
                  loading={saving}
                  onClick={async () => {
                    setSaving(true);
                    await patch({ answer: "" }, "Answer cleared");
                    setSaving(false);
                    setAnswering(false);
                  }}
                >
                  Clear answer
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setAnswerDraft(q.answer);
                  setAnswering(false);
                }}
              >
                Cancel
              </Button>
            </div>
          </div>
        ) : null}

        {editing ? (
          <div className="space-y-2">
            <Textarea
              aria-label="Edit question text"
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={2}
              className="text-xs"
            />
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="primary"
                loading={saving}
                onClick={async () => {
                  setSaving(true);
                  await patch({ text }, "Question updated");
                  setSaving(false);
                  setEditing(false);
                }}
              >
                Save
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setText(q.text);
                  setEditing(false);
                }}
              >
                Cancel
              </Button>
            </div>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center gap-1">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setAnswering((a) => !a)}
          >
            {q.status === "answered" ? "Edit answer" : "Answer"}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setEditing((e) => !e)}
          >
            Edit
          </Button>
          <div
            className="flex items-center gap-0.5 rounded-md border border-line px-1 py-0.5"
            role="group"
            aria-label="Change priority"
          >
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                onClick={() => patch({ priority: n }, `Priority set to ${n}`)}
                className="rounded-lg p-1.5 text-line-strong transition-colors hover:text-warn"
                aria-label={`Set priority ${n}`}
                aria-pressed={q.priority === n}
              >
                <Star
                  className={cn(
                    "h-3 w-3",
                    n <= q.priority && "fill-warn/70 text-warn/70",
                  )}
                />
              </button>
            ))}
          </div>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => patch({ dismissed: true }, "Question hidden")}
          >
            Hide
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={async () => {
              await api.deleteQuestion(q.id);
              const fresh = await api.getProject(projectId);
              onDone(fresh);
              push({ title: "Question deleted", tone: "info" });
            }}
          >
            <Trash2 className="h-3 w-3" />
          </Button>
          <span className="ml-auto">
            <Button
              size="sm"
              variant="ghost"
              onClick={async () => {
                const ok = await navigator.clipboard
                  .writeText(q.text)
                  .then(() => true)
                  .catch(() => false);
                push(
                  ok
                    ? { title: "Question copied", tone: "success" }
                    : { title: "Clipboard blocked", tone: "error" },
                );
              }}
            >
              <Copy className="h-3 w-3" /> Copy
            </Button>
          </span>
        </div>
      </div>
    </Expandable>
  );
}

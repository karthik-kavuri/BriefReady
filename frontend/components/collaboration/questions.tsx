"use client";

import * as React from "react";
import Link from "next/link";
import {
  Check,
  ChevronsDownUp,
  ChevronsUpDown,
  CircleCheck,
  Plus,
  Send,
  Sparkles,
  Star,
  Trash2,
} from "lucide-react";
import { api } from "@/lib/api";
import type { AnswerSuggestion, Project, Question, Requirement } from "@/lib/types";
import { cn } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Input,
  Textarea,
} from "@/components/ui/primitives";
import {
  CopyButton,
  EmptyState,
  Evidence,
  Expandable,
  SearchField,
} from "@/components/bits";
import { useToast } from "@/components/ui/toast";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { call, Feedback, GroupMember, useResource } from "./shared";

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

type OwnerBoardProps = {
  mode: "owner";
  project: Project;
  onChange: (project: Project) => void;
};

type ClientBoardProps = {
  mode: "client";
  root: string;
  questions: Question[];
  requirements?: Requirement[];
  api: string;
  suggestions?: AnswerSuggestion[];
  suggestionsError?: string;
  suggestionRevision?: string;
  onRefresh?: () => void | Promise<void>;
};

export type QuestionsBoardProps = OwnerBoardProps | ClientBoardProps;

const automaticSuggestionRequests = new Map<string, Promise<{ items: AnswerSuggestion[] }>>();

function loadAutomaticSuggestions(url: string, revision?: string) {
  const key = JSON.stringify([url, revision]);
  const existing = automaticSuggestionRequests.get(key);
  if (existing) return existing;
  const request = call<{ items: AnswerSuggestion[] }>(url);
  automaticSuggestionRequests.set(key, request);
  const cleanup = () => {
    if (automaticSuggestionRequests.get(key) === request) automaticSuggestionRequests.delete(key);
  };
  request.then(cleanup, cleanup);
  return request;
}

export function QuestionsBoard(props: QuestionsBoardProps) {
  const questions = props.mode === "owner" ? props.project.questions : props.questions;
  const requirements = props.mode === "owner" ? props.project.requirements : props.requirements ?? [];
  const [automatic, setAutomatic] = React.useState<AnswerSuggestion[]>([]);
  const [automaticError, setAutomaticError] = React.useState("");
  const [automaticLoading, setAutomaticLoading] = React.useState(false);
  const [retryDrafts, setRetryDrafts] = React.useState(0);
  const generationRevision = props.mode === "owner" ? props.project.suggestion_revision : props.suggestionRevision;
  const suggestionApi = props.mode === "owner" ? `/collaboration/owner/${props.project.id}` : props.api;
  const questionSignature = JSON.stringify(questions
    .filter(q => !q.dismissed && q.status === "open")
    .sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))
    .map(q => [q.id, q.text]));
  const { push } = useToast();
  const [query, setQuery] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [open, setOpen] = React.useState<Record<string, boolean>>(() => {
    if (props.mode !== "client") return {};
    const firstOpen = [...props.questions]
      .filter((question) => !question.dismissed && question.status === "open")
      .sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))[0];
    return firstOpen ? { [firstOpen.id]: true } : {};
  });
  React.useEffect(() => {
    let cancelled = false;
    setAutomatic([]); setAutomaticError(""); setAutomaticLoading(false);
    // Owner drafts are requested only when the freelancer asks for suggestions
    // on a specific question. Client boards keep automatic project-question drafts.
    if (props.mode === "owner" || questionSignature === "[]") return;
    const ids = (JSON.parse(questionSignature) as [string, string][]).map(([id]) => id);
    // Deliver the first expanded question immediately, then review the rest in
    // independent batches so a failed review cannot hide already verified drafts.
    const prepare = async () => {
      setAutomaticLoading(true);
      let querySize = 1;
      while (ids.length && !cancelled) {
        const query = new URLSearchParams();
        const batch = ids.splice(0, querySize);
        querySize = 8;
        for (const id of batch) query.append("targets", id);
        try {
          const data = await loadAutomaticSuggestions(`${suggestionApi}/suggestions?${query}`, generationRevision);
          if (cancelled) return;
          if (generationRevision && data.items.some(item => item.revision !== generationRevision)) {
            setAutomaticError("The project changed. Refresh to review the latest suggestions.");
            break;
          }
          setAutomatic(current => [...current, ...data.items]);
        } catch {
          if (!cancelled) setAutomaticError("Some suggestions are unavailable. You can still write your answer.");
        }
      }
      if (!cancelled) setAutomaticLoading(false);
    };
    void prepare();
    return () => { cancelled = true; };
  }, [props.mode, suggestionApi, generationRevision, questionSignature, retryDrafts]);
  const suggestions = (props.mode === "client" ? props.suggestions ?? automatic : automatic)
    .filter(item => !generationRevision || item.revision === generationRevision);
  const suggestionsError = (props.mode === "client" ? props.suggestionsError : "") || automaticError;
  const [adding, setAdding] = React.useState(false);
  const [newQuestion, setNewQuestion] = React.useState("");
  const [newPriority, setNewPriority] = React.useState(3);
  const [sharingQuestion, setSharingQuestion] = React.useState<Question | null>(null);
  const [selectedClients, setSelectedClients] = React.useState<string[]>([]);
  const [sharing, setSharing] = React.useState(false);
  const members = useResource<{ members: GroupMember[] }>(
    props.mode === "owner" ? `/projects/${props.project.id}/members` : null,
  );
  const eligibleClients = (members.data?.members ?? []).filter(
    (member) => member.status === "active" && member.permissions.includes("answer"),
  );

  const requirementMap = new Map(requirements.map((row) => [row.id, row]));
  const linkedRequirement = (q: Question) =>
    q.requirement_id ? requirementMap.get(q.requirement_id) : undefined;
  const groupFor = (q: Question) => {
    const requirement = linkedRequirement(q);
    return fieldGroups[q.field] ??
      (requirement?.field === "feature" ? requirement.title : "Project-wide questions");
  };

  const visible = questions
    .filter((q) => !q.dismissed && (statusFilter === "all" || q.status === statusFilter))
    .filter((q) => {
      const term = query.trim().toLowerCase();
      if (!term) return true;
      return [q.text, q.answer, q.answer_quote, q.field, q.code, groupFor(q)]
        .join(" ")
        .toLowerCase()
        .includes(term);
    })
    .sort((a, b) => {
      if (a.status !== b.status) return a.status === "open" ? -1 : 1;
      return b.priority - a.priority;
    });

  const groups = new Map<string, Question[]>();
  for (const q of visible) {
    const name = groupFor(q);
    const group = groups.get(name);
    if (group) group.push(q);
    else groups.set(name, [q]);
  }

  const openQuestions = questions.filter((q) => !q.dismissed && q.status === "open");
  const unanswered = [...openQuestions].sort((a, b) => b.priority - a.priority);
  const answered = questions.filter((q) => !q.dismissed && q.status === "answered");
  const loadSuggestion = async (questionId: string) => {
    if (props.mode === "owner") {
      const { items } = await api.suggestAnswer(props.project.id, questionId);
      return items.find((item) => item.question_id === questionId);
    }
    const { items } = await call<{ items: AnswerSuggestion[] }>(
      `${props.api}/suggestions?question_id=${encodeURIComponent(questionId)}`,
    );
    return items.find((item) => item.question_id === questionId);
  };
  const openSharing = (question: Question) => {
    setSelectedClients(question.shared
      ? question.shared_with == null
        ? eligibleClients.map((member) => member.id)
        : question.shared_with
      : []);
    setSharingQuestion(question);
  };
  const saveSharing = async () => {
    if (props.mode !== "owner" || !sharingQuestion) return;
    setSharing(true);
    try {
      await api.shareQuestions(props.project.id, [sharingQuestion.id], selectedClients.length > 0, selectedClients);
      props.onChange(await api.getProject(props.project.id));
      setSharingQuestion(null);
      push({
        title: selectedClients.length ? "Question shared" : "Question unshared",
        description: selectedClients.length ? "Only selected clients can see and answer this question." : undefined,
        tone: "success",
      });
    } catch (error) {
      push({
        title: "Could not update question sharing",
        description: error instanceof Error ? error.message : "",
        tone: "error",
      });
    } finally {
      setSharing(false);
    }
  };

  return (
    <>
    <section aria-labelledby="questions">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-2">
          <h3 id="questions" className="text-[13px] font-medium text-ink">
            Questions checklist
          </h3>
          <Badge tone={openQuestions.length ? "warn" : "accent"}>
            {openQuestions.length} open · {answered.length} answered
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
          {props.mode === "owner" && (
            <Button size="sm" variant="ghost" onClick={() => setAdding((value) => !value)}>
              <Plus className="h-3.5 w-3.5" /> Add
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              const next: Record<string, boolean> = {};
              visible.forEach((q) => (next[q.id] = true));
              setOpen(next);
            }}
          >
            <ChevronsUpDown className="h-3.5 w-3.5" /> Expand
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setOpen({})}>
            <ChevronsDownUp className="h-3.5 w-3.5" /> Collapse
          </Button>
          {props.mode === "owner" && (
            <CopyButton
              label="Copy unanswered"
              text={unanswered.map((q, i) => `${i + 1}. ${q.text}`).join("\n\n")}
              review={async (text) => (await api.reviewShare(props.project.id, "questions", text)).text}
            />
          )}
        </div>
      </div>

      {automaticLoading && (
        <p role="status" className="mb-3 flex items-center gap-2 text-xs text-muted">
          <Sparkles className="h-4 w-4 text-accent" aria-hidden="true" />
          {suggestions.length ? "Preparing the remaining suggestions…" : "Checking suggested answers against the project…"}
          You can answer while you wait.
        </p>
      )}
      {suggestionsError && !automaticLoading && (
        <p className="mb-2 rounded-lg border border-line bg-bg/60 p-3 text-xs text-muted">
          {suggestionsError}
          <Button variant="ghost" onClick={() => setRetryDrafts(value => value + 1)}>Retry suggestions</Button>
        </p>
      )}

      {props.mode === "owner" && adding ? (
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
                  await api.addQuestion(props.project.id, {
                    text: newQuestion.trim(),
                    field: "general",
                    priority: newPriority,
                  });
                  const fresh = await api.getProject(props.project.id);
                  props.onChange(fresh);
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

      {visible.length === 0 ? (
        <EmptyState
          icon={CircleCheck}
          title={query ? "No questions match that search" : "No questions in this view"}
          description={
            query
              ? "Try a different term."
              : props.mode === "owner"
                ? "Try a different status or add a question."
                : "There are no active questions for this project yet. New questions will appear here automatically when your freelancer adds them."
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
                    onToggle={() => setOpen((current) => ({ ...current, [q.id]: !current[q.id] }))}
                    mode={props.mode}
                    projectId={props.mode === "owner" ? props.project.id : undefined}
                    onProjectChange={props.mode === "owner" ? props.onChange : undefined}
                    onShareQuestion={props.mode === "owner" ? openSharing : undefined}
                    apiBase={props.mode === "client" ? props.api : undefined}
                    historyRoot={props.mode === "owner"
                      ? `/projects/${props.project.id}/history`
                      : props.root}
                    suggestion={suggestions?.find((item) => item.question_id === q.id)}
                    generationRevision={generationRevision}
                    loadSuggestion={loadSuggestion}
                    onRefresh={props.mode === "client" ? props.onRefresh : undefined}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </section>
    <Dialog open={!!sharingQuestion} onOpenChange={(isOpen) => { if (!isOpen && !sharing) setSharingQuestion(null); }}>
      <DialogContent title="Choose clients" description="Only selected clients with question access will see this clarification.">
        <Feedback error={members.error} busy={!members.data && !members.error} />
        {members.error && <Button variant="ghost" onClick={members.load}>Retry client list</Button>}
        {eligibleClients.length === 0 && members.data && <p className="text-sm text-muted">
          Add an active client with question-answer permission before sharing.
        </p>}
        {eligibleClients.length > 0 && <fieldset className="max-h-72 space-y-1 overflow-y-auto">
          <legend className="mb-2 text-sm font-semibold">Share this question with</legend>
          {eligibleClients.map((member) => <label key={member.id} className="flex min-h-10 items-center gap-2 rounded-md px-2 text-sm hover:bg-bg">
            <input type="checkbox" checked={selectedClients.includes(member.id)} disabled={sharing}
              onChange={(event) => setSelectedClients((current) => event.target.checked
                ? [...current, member.id]
                : current.filter((id) => id !== member.id))} />
            <span>{member.name}</span>{member.role && <span className="text-xs text-muted">· {member.role}</span>}
          </label>)}
        </fieldset>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" disabled={sharing} onClick={() => setSharingQuestion(null)}>Cancel</Button>
          <Button variant="primary" loading={sharing}
            disabled={!members.data || eligibleClients.length === 0 || (!selectedClients.length && !sharingQuestion?.shared)}
            onClick={() => void saveSharing()}>
            {selectedClients.length ? "Share question" : sharingQuestion?.shared ? "Unshare question" : "Select clients"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
    </>
  );
}

function QuestionCard({
  q,
  sourceQuote,
  open,
  onToggle,
  mode,
  projectId,
  onProjectChange,
  onShareQuestion,
  apiBase,
  historyRoot,
  suggestion: incomingSuggestion,
  generationRevision,
  loadSuggestion,
  onRefresh,
}: {
  q: Question;
  sourceQuote?: string;
  open: boolean;
  onToggle: () => void;
  mode: "owner" | "client";
  projectId?: string;
  onProjectChange?: (project: Project) => void;
  onShareQuestion?: (question: Question) => void;
  apiBase?: string;
  historyRoot?: string;
  suggestion?: AnswerSuggestion;
  generationRevision?: string;
  loadSuggestion: (questionId: string) => Promise<AnswerSuggestion | undefined>;
  onRefresh?: () => void | Promise<void>;
}) {
  const { push } = useToast();
  const [text, setText] = React.useState(q.text);
  const [editing, setEditing] = React.useState(false);
  const [answerDraft, setAnswerDraft] = React.useState(q.answer);
  const [answering, setAnswering] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [suggestion, setSuggestion] = React.useState<AnswerSuggestion | undefined>(incomingSuggestion);
  const [suggesting, setSuggesting] = React.useState(false);
  const [suggestionError, setSuggestionError] = React.useState("");
  const [aiDraft, setAiDraft] = React.useState(false);
  const [reviewed, setReviewed] = React.useState(false);
  const [selectedSuggestion, setSelectedSuggestion] = React.useState<{ id?: string; revision?: string }>();
  const editingAnswer = React.useRef(answering);
  React.useEffect(() => { editingAnswer.current = answering; }, [answering]);
  const draftIsStale = !!selectedSuggestion?.revision && selectedSuggestion.revision !== generationRevision;

  const canEditClientAnswer = mode === "client" && q.status === "answered"
    && q.can_edit_answer === true;

  React.useEffect(() => {
    setSuggestion(incomingSuggestion);
  }, [incomingSuggestion, generationRevision]);
  const suggestionRequest = React.useRef(0);
  React.useEffect(() => {
    suggestionRequest.current++;
    setSuggesting(false);
    setSuggestionError("");
    setReviewed(false);
  }, [generationRevision]);

  React.useEffect(() => {
    setText(q.text);
    setReviewed(false);
    // A newer question or accepted project fact must not erase an in-progress answer.
    if (editingAnswer.current && q.status === "open") return;
    setAnswerDraft(q.answer);
    setSelectedSuggestion(undefined);
    setAiDraft(false);
    setAnswering(false);
  }, [q.text, q.answer, q.status]);

  const fillAnswerDraft = (draft: string, index?: number) => {
    setSelectedSuggestion({ id: index === undefined ? undefined : suggestion?.options?.[index]?.id,
                            revision: suggestion?.revision ?? generationRevision });
    setAnswerDraft(draft);
    setAiDraft(true);
    setReviewed(false);
    setAnswering(true);
  };

  const suggest = async () => {
    const request = ++suggestionRequest.current;
    setSuggesting(true);
    setSuggestionError("");
    try {
      const item = await loadSuggestion(q.id);
      if (request !== suggestionRequest.current) return;
      if (generationRevision && item?.revision !== generationRevision) {
        setSuggestionError("The project changed. Refresh before requesting suggestions again.");
        return;
      }
      if (!item?.alternatives.length) throw new Error("No draft was returned.");
      setSuggestion(item);
      if (mode === "owner" && !answerDraft.trim()) {
        setAnswerDraft(current => current || item.alternatives[0]);
        setSelectedSuggestion({ id: item.options?.[0]?.id, revision: item.revision });
        setAiDraft(true);
        setReviewed(false);
        setAnswering(true);
      }
    } catch {
      if (request === suggestionRequest.current) setSuggestionError("AI drafts are unavailable. Try again or enter your answer.");
    } finally {
      if (request === suggestionRequest.current) setSuggesting(false);
    }
  };

  const patch = async (payload: Record<string, unknown>, message: string) => {
    if (mode !== "owner" || !projectId || !onProjectChange) return false;
    try {
      const res = (await api.updateQuestion(q.id, payload)) as { revalidated?: boolean };
      const fresh = await api.getProject(projectId);
      onProjectChange(fresh);
      push({
        title: message,
        description: res?.revalidated
          ? "The previous answer was cleared because the question changed materially."
          : undefined,
        tone: res?.revalidated ? "info" : "success",
      });
      return true;
    } catch (e) {
      push({
        title: "Could not update the question",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
      return false;
    }
  };

  const submitClientAnswer = async () => {
    if (mode !== "client" || !apiBase) return;
    setSaving(true);
    try {
      await call(`${apiBase}/reviews`, "POST", {
        kind: "answer",
        entity_id: q.id,
        body: answerDraft.trim(),
        source_suggestion_id: selectedSuggestion?.id ?? "",
      });
      setAnswering(false);
      setReviewed(false);
      setAiDraft(false);
      push({ title: q.status === "answered" ? "Answer updated" : "Answer added to the project", tone: "success" });
      await onRefresh?.();
    } catch (e) {
      push({
        title: "Could not submit answer",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setSaving(false);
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
              {mode === "owner" && q.can_edit_answer === true ? "Recorded answer" : q.answer_response_id ? "Project answer" : "Manual answer"}
            </p>
            {q.answer_author && <p className="mt-1 text-[11px] text-muted">Answered by {q.answer_author}</p>}
            <p className="mt-1 text-[13px] text-ink">{q.answer}</p>
            {q.budget_answer?.question_id === q.id ? (
              <p role="status" className={cn("mt-2 text-sm font-medium", q.budget_answer.status === "applied" ? "text-accent" : "text-warn")}>
                {q.budget_answer.status === "review"
                  ? `${q.budget_answer.amount} proposed. The existing budget stays in place until reviewed.`
                  : q.budget_answer.status === "applied"
                    ? `Budget cap saved: ${q.budget_answer.amount}. The estimate is unchanged.`
                    : q.budget_answer.status === "kept"
                      ? "The freelancer kept the existing project budget."
                      : "Answer saved. Confirm one budget amount in the project currency to update the budget."}
              </p>
            ) : null}
            {q.answer_quote ? (
              <Evidence quote={q.answer_quote} className="mt-1.5 block" />
            ) : null}
          </div>
        ) : null}

        {mode === "client" && historyRoot && (
          <Link className="text-sm font-medium text-accent underline-offset-2 hover:underline"
            href={`${historyRoot}/questions/history/${q.id}`}>
            View answer history
          </Link>
        )}
        {mode === "owner" && projectId && historyRoot && (
          <Link className="text-sm font-medium text-accent underline-offset-2 hover:underline"
            href={`${historyRoot}/answers/${q.id}`}>
            View answer history
          </Link>
        )}

        {q.status === "open" && suggestion && (
          <section className="rounded-lg border border-line bg-white p-3">
            <h5 className="text-sm font-semibold">Suggested answers</h5>
            {suggestion.why && <p className="mt-1 text-xs text-muted">{suggestion.why}</p>}
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {suggestion.alternatives.map((draft, index) => (
                <button
                  type="button"
                  key={index}
                  aria-pressed={answering && answerDraft === draft}
                  className="br-answer-option rounded-lg border border-line p-2.5 text-left text-xs"
                  onClick={() => fillAnswerDraft(draft, index)}
                  disabled={saving}
                >
                  <span className="block font-medium">{draft}</span>
                  <span className="mt-1 block text-muted">{suggestion.tradeoffs[index]}</span>
                  {suggestion.options?.[index] && <span className="mt-2 block text-xs text-accent">
                    {suggestion.options[index].classification === "supported" ? "Supported by project evidence" :
                      suggestion.options[index].classification === "technical" ? "Technical recommendation" :
                      suggestion.options[index].classification === "scope_expansion" ? "Additional scope · separate approval required" : "Needs confirmation"}
                  </span>}
                </button>
              ))}
            </div>
            {suggestion.options && <details className="mt-3 text-xs text-muted"><summary>Supporting evidence</summary>
              {suggestion.options.map(option => <div key={option.id} className="mt-2 border-t border-line pt-2"><p className="font-medium">{option.draft}</p>
                {option.evidence.map((ref, index) => <blockquote key={index} className="mt-1 border-l-2 border-line pl-2">{ref.label}: {ref.quote}</blockquote>)}
              </div>)}
            </details>}
          </section>
        )}
        {suggestionError && <p role="alert" className="text-xs text-danger">{suggestionError}</p>}
        {draftIsStale && answering && <p role="status" className="text-xs text-warn">The project changed after this draft was selected. Your text is preserved; review it against the latest decisions before submitting.</p>}

        {answering && (
          <div className="space-y-2 rounded-lg border border-line bg-bg/40 p-2.5">
            <Textarea
              autoFocus
              value={answerDraft}
              onChange={(e) => {
                setAnswerDraft(e.target.value);
                setReviewed(false);
                if (mode === "client") setAiDraft(false);
              }}
              disabled={suggesting || saving}
              maxLength={2000}
              rows={2}
              placeholder={mode === "owner" ? "Type the answer to this question…" : "Write your answer…"}
              className="text-xs"
              aria-label={mode === "owner" ? "Manual answer" : "Your answer"}
            />
            {mode === "owner" && aiDraft && (
              <label className="flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={reviewed}
                  onChange={(event) => setReviewed(event.target.checked)}
                />
                I’ve checked this draft against the client’s answer.
              </label>
            )}
            <div className="flex flex-wrap items-center gap-2">
              {mode === "owner" ? (
                <>
                  <Button
                    size="sm"
                    variant="primary"
                    loading={saving}
                    disabled={suggesting || !answerDraft.trim() || (aiDraft && !reviewed)}
                    onClick={async () => {
                      setSaving(true);
                      const saved = await patch({ answer: answerDraft.trim() }, "Answer saved to the project");
                      setSaving(false);
                      if (saved) setAnswering(false);
                    }}
                  >
                    Save answer
                  </Button>
                  {q.status === "answered" && !q.answer_response_id ? (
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
                </>
              ) : (
                <Button
                  size="sm"
                  variant="primary"
                  loading={saving}
                  disabled={suggesting || !answerDraft.trim()}
                  onClick={submitClientAnswer}
                >
                  <Send className="h-3.5 w-3.5" /> {q.status === "answered" ? "Save answer" : "Submit answer"}
                </Button>
              )}
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setSelectedSuggestion(undefined);
                  setAnswerDraft(q.answer);
                  setAiDraft(false);
                  setReviewed(false);
                  setAnswering(false);
                }}
              >
                Cancel
              </Button>
            </div>
          </div>
        )}

        {editing && (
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
        )}

        <div className="flex flex-wrap items-center gap-1">
          {mode === "owner" ? (
            <>
              {q.can_edit_answer !== false && <Button size="sm" variant="secondary" onClick={() => setAnswering((value) => !value)}>
                {q.status === "answered" ? "Edit answer" : "Answer"}
              </Button>}
              {q.status === "open" && !suggestion && (
                <Button size="sm" variant="ghost" loading={suggesting} disabled={saving} onClick={suggest}>
                  <Sparkles className="h-3.5 w-3.5" /> Suggest answers
                </Button>
              )}
              <Button size="sm" variant={q.shared ? "secondary" : "ghost"}
                onClick={() => onShareQuestion?.(q)}>
                {q.shared ? "Manage clients" : "Share with client"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setEditing((value) => !value)}>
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
              <Button size="sm" variant="ghost" onClick={() => patch({ dismissed: true }, "Question hidden")}>
                Hide
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={async () => {
                  if (!projectId || !onProjectChange) return;
                  await api.deleteQuestion(q.id);
                  const fresh = await api.getProject(projectId);
                  onProjectChange(fresh);
                  push({ title: "Question deleted", tone: "info" });
                }}
              >
                <Trash2 className="h-3 w-3" />
              </Button>
              <span className="ml-auto">
                <CopyButton
                  label="Copy question"
                  text={q.text}
                  review={async (value) => (await api.reviewShare(projectId!, "questions", value)).text}
                />
              </span>
            </>
          ) : (
            <>
              {q.status === "open" && (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => setAnswering((value) => !value)}
                >
                  {answering ? "Close answer" : "Answer"}
                </Button>
              )}
              {canEditClientAnswer && (
                <Button size="sm" variant="secondary" onClick={() => {
                  setSelectedSuggestion(undefined);
                  setAnswerDraft(q.answer);
                  setAnswering(value => !value);
                }}>
                  {answering ? "Close editor" : "Edit answer"}
                </Button>
              )}
            </>
          )}
        </div>
      </div>
    </Expandable>
  );
}

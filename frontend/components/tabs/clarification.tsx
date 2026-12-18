"use client";

import * as React from "react";
import { ArrowDownRight, Check, Minus, Plus, Send, Sparkles, X } from "lucide-react";
import { ResponsesTab } from "@/components/tabs/responses";
import { api } from "@/lib/api";
import type { Conflict, Project, ScopeChange } from "@/lib/types";
import { cn, timeAgo } from "@/lib/utils";
import { Badge, Button, Card, SectionLabel, Textarea } from "@/components/ui/primitives";
import { Evidence } from "@/components/bits";
import { useToast } from "@/components/ui/toast";
import { useSearchParams } from "next/navigation";
import { useResource } from "@/components/collaboration/shared";
import type { EvidenceSuggestion } from "@/lib/types";
import { EvidenceSuggestions, suggestionLabels } from "@/components/evidence-suggestions";
import { QuestionsBoard } from "@/components/collaboration/questions";

export function ClarificationTab({
  project,
  onChange,
  view,
  onView,
}: {
  project: Project;
  onChange: (p: Project) => void;
  view: string | null;
  onView: (view: string) => void;
}) {
  const { push } = useToast();
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const selected = view === "history" ? "history" : "questions";
  const [submitted, setSubmitted] = React.useState({ text: "", latestId: "" });
  const latest = project.responses[0];
  const processing = project.operation?.kind === "process_response" &&
    ["queued", "running"].includes(project.operation.status);
  const processingError = project.operation?.kind === "process_response" && project.operation.status === "failed"
    ? project.operation.error : "";
  React.useEffect(() => {
    if (submitted.text && latest && latest.id !== submitted.latestId && latest.text === submitted.text) {
      setText("");
      setSubmitted({ text: "", latestId: "" });
      push({ title: "Response processed", description: latest.summary, tone: "success" });
      onView("history");
    }
  }, [submitted, latest, push, onView]);

  const submitResponse = async () => {
    const original = text.trim();
    if (original.length < 4) return;
    setBusy(true);
    try {
      const result = await api.addResponse(project.id, original, true);
      setSubmitted({ text: original, latestId: latest?.id ?? "" });
      onChange(result.project);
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

  return (
    <div className="page-enter space-y-5">
      <nav aria-label="Clarification sections" className="flex flex-wrap gap-1.5 border-b border-line pb-2">
        {[["questions", "Questions & responses"], ["history", "Response history"]].map(([id, label]) => (
          <Button key={id} size="sm" variant={selected === id ? "secondary" : "ghost"} aria-current={selected === id ? "page" : undefined} onClick={() => onView(id)}>{label}</Button>
        ))}
      </nav>
      {selected === "history" && <ResponsesTab project={project}
        renderChange={(change) => <ScopeChangeCard key={change.id} change={change} onDone={onChange}
          affectedTasks={change.change_type === "add" ? [] : project.plan.tasks.filter((task) =>
            !task.archived && task.source_ids.some((id) => project.plan.source_labels[id]?.toLowerCase() === change.feature_name.toLowerCase())
          ).map((task) => task.title)}
        />}
        renderConflict={(conflict) => <ConflictCard key={conflict.id} conflict={conflict} projectId={project.id} onDone={onChange} />}
      />}
      {selected === "questions" && <div className="space-y-5">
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
              disabled={busy || processing}
              rows={3}
              placeholder={"Paste the client’s latest message."}
              className="bg-bg/60 text-[14px]"
              aria-label="New client response"
            />
            {processingError && <p role="alert" className="mt-2 text-sm text-danger">{processingError}</p>}
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              <Button
                variant="primary"
                loading={busy || processing}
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
        <QuestionsBoard mode="owner" project={project} onChange={onChange} />
      </div>}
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
  const [suggestOpen, setSuggestOpen] = React.useState(false);
  const params = useSearchParams();
  const suggestionId = params.get("suggestion");
  const suggested = useResource<EvidenceSuggestion>(suggestionId ? `/projects/${projectId}/suggestions/${suggestionId}` : null);
  const item = suggested.data?.target_id === conflict.id && suggested.data.action === "conflict" ? suggested.data : undefined;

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
      <span id={`conflict-${conflict.id}`} />
      {item && <div className="mb-4 rounded-lg border border-line bg-white p-3 text-sm"><strong>{suggestionLabels[item.classification]}</strong><p className="mt-2 whitespace-pre-wrap">{item.edited_text || item.draft}</p><p className="mt-2 text-xs text-muted">{item.why} Review the evidence and choose a resolution below.</p></div>}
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

      {conflict.status !== "open" && <Badge tone="neutral">{conflict.status} {conflict.resolved_value}</Badge>}
      {conflict.status === "open" && suggestOpen && <EvidenceSuggestions projectId={projectId} surface="conflicts" targetId={conflict.id} onChanged={async () => onDone(await api.getProject(projectId))} />}
      {conflict.status === "open" && <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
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
        <Button
          type="button"
          size="sm"
          variant="ghost"
          aria-expanded={suggestOpen}
          onClick={() => setSuggestOpen((value) => !value)}
        >
          <Sparkles className="h-3 w-3" aria-hidden /> {suggestOpen ? "Hide suggestion" : "Suggest resolution"}
        </Button>
        <span className="ml-auto text-[12px] text-faint">
          Choose which value to use in the brief.
        </span>
      </div>}
    </Card>
  );
}

/* --------------------------------------------------------------- scope change */

function ScopeChangeCard({
  change,
  onDone,
  affectedTasks,
}: {
  change: ScopeChange;
  affectedTasks: string[];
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

      {!!affectedTasks.length && ["pending", "later"].includes(change.decision) && (
        <details className="mt-2 text-sm text-muted">
          <summary className="cursor-pointer">Plan tasks affected ({affectedTasks.length})</summary>
          <ul className="ml-4 mt-1 list-disc">{affectedTasks.map((title) => <li key={title}>{title}</li>)}</ul>
        </details>
      )}
      {change.decision === "yes" && <Badge tone="accent">Accepted and applied</Badge>}
      {change.decision === "no" && <Badge tone="neutral">Rejected</Badge>}
      {["pending", "later"].includes(change.decision) && <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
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
          Accepting updates the project scope, costs and brief.
        </span>
      </div>}
    </Card>
  );
}

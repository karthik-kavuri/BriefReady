"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { EvidenceSuggestion } from "@/lib/types";
import { BrandLoader } from "@/components/brand-loader";
import { Button, Textarea } from "@/components/ui/primitives";
import { call, Feedback, useResource } from "@/components/collaboration/shared";

export const suggestionLabels = {
  supported: "Supported by evidence", technical: "Technical recommendation",
  confirmation: "Needs confirmation", scope_expansion: "Additional scope · separate approval required",
};

const surfaceCopy: Record<EvidenceSuggestionsSurface, { title: string; description: string }> = {
  requirements: {
    title: "Suggested requirement updates",
    description: "Reviewed against the latest available evidence before you change requirements.",
  },
  conflicts: {
    title: "Suggested conflict resolution",
    description: "Draft reasoning grounded in the conflicting evidence. You still choose the resolution.",
  },
  scope: {
    title: "Suggested scope changes",
    description: "Reviewed against the latest available evidence. Proposals stay separate from agreed scope.",
  },
  brief: {
    title: "Suggested brief edits",
    description: "Drafts based on the latest evidence, ready to review inside this editor before saving.",
  },
  planner: {
    title: "Suggested task details",
    description: "Reviewed against confirmed evidence and current plan dependencies before you apply them.",
  },
  reversal: {
    title: "Suggested reversal rationale",
    description: "Reviewed against the revision impact before you submit this request.",
  },
};

export type EvidenceSuggestionsSurface = "requirements" | "conflicts" | "scope" | "brief" | "planner" | "reversal";

export function EvidenceSuggestions({ projectId, surface, targetId = "", operation = "revert", title, description, onUse, onChanged }: {
  projectId: string;
  surface: EvidenceSuggestionsSurface;
  targetId?: string;
  operation?: string;
  title?: string;
  description?: string;
  onUse?: (text: string, suggestion: EvidenceSuggestion) => void;
  onChanged?: () => void | Promise<void>;
}) {
  const context = useResource<{ revision: string; available: boolean }>(`/projects/${projectId}/suggestions/context`);
  const [result, setResult] = React.useState<{ revision: string; items: EvidenceSuggestion[] }>();
  const [error, setError] = React.useState("");
  const [loading, setLoading] = React.useState(false);
  const [attempt, setAttempt] = React.useState(0);
  const revision = context.data?.revision;
  const copy = surfaceCopy[surface];
  const heading = title ?? copy.title;
  React.useEffect(() => {
    let cancelled = false;
    setResult(undefined); setError("");
    if (!revision || !context.data?.available || context.error) return;
    setLoading(true);
    const query = new URLSearchParams({ surface, target_id: targetId, operation });
    void call<{ revision: string; items: EvidenceSuggestion[] }>(`/projects/${projectId}/suggestions?${query}`).then(data => {
      if (!cancelled && data.revision === revision) setResult(data);
      else if (!cancelled) void context.load();
    }).catch(() => { if (!cancelled) setError("Suggestions could not be prepared. Your project is unchanged."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
    // Context revisions, rather than object identity, determine when inference is needed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, surface, targetId, operation, revision, attempt, context.error]);
  const current = !context.error && result && result.revision === revision ? result.items : [];
  if (!context.data?.available && !context.error) return null;
  return <section className="br-sheet my-4 space-y-3" aria-label={heading}>
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h3 className="text-sm font-semibold">{heading}</h3>
        <p className="mt-1 text-xs text-muted">{description ?? copy.description}</p></div>
      {(error || context.error) && <Button type="button" variant="secondary" onClick={() => { void context.load(); setAttempt(value => value + 1); }}>Retry suggestions</Button>}
    </div>
    <Feedback error={error || context.error} busy={loading} />
    {loading && <BrandLoader inline label="Reviewing the evidence for this draft…" />}
    {!loading && !error && !context.error && current.length === 0 && <p className="text-sm text-muted">No further suggestions for this draft.</p>}
    <div className="space-y-3">{current.map(item => <SuggestionCard key={item.id} item={item} project={projectId}
      onUse={surface === "planner" && (item.action !== "task" || (!targetId && !!item.target_id)) ? undefined : onUse} onChanged={onChanged} />)}</div>
  </section>;
}

function SuggestionCard({ item, project, onUse, onChanged }: {
  item: EvidenceSuggestion; project: string;
  onUse?: (text: string, suggestion: EvidenceSuggestion) => void;
  onChanged?: () => void | Promise<void>;
}) {
  const router = useRouter();
  const [draft, setDraft] = React.useState(item.edited_text || (item.action === "task" ? item.task?.description : undefined) || item.draft);
  const [status, setStatus] = React.useState(item.status);
  const [entity, setEntity] = React.useState(item.entity_id);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const use = async (ignore = false) => {
    setBusy(true); setError("");
    try {
      const action = ignore ? "ignore" : ["question", "scope"].includes(item.action) ? item.action : "use";
      const result = await call<{ status: string; entity_id?: string }>(`/projects/${project}/suggestions/${item.id}/actions`, "POST", { action, text: draft });
      setStatus(result.status); setEntity(result.entity_id);
      if (ignore) return;
      if (onUse) onUse(draft, item);
      else if (item.action === "task") router.push(`/projects/${project}/planner/task/${item.target_id || "new"}?suggestion=${item.id}`);
      else if (item.action === "brief") router.push(`/projects/${project}?tab=brief&suggestion=${item.id}`);
      else if (item.action === "conflict") router.push(`/projects/${project}?tab=clarification&view=history&suggestion=${item.id}#conflict-${item.target_id}`);
      await onChanged?.();
    } catch { setError("This suggestion could not be used. Refresh if the project has changed."); }
    finally { setBusy(false); }
  };
  if (status === "ignored") return <p className="text-xs text-muted">Suggestion ignored for this project revision.</p>;
  return <article data-suggestion-action={item.action} className="rounded-xl border border-line bg-white p-3 sm:p-4">
    <div className="flex flex-wrap items-start justify-between gap-2"><h3 className="min-w-0 break-words text-sm font-semibold">{item.title}</h3>
      <span className="text-xs text-accent">{suggestionLabels[item.classification]}</span></div>
    <p className="mt-2 text-sm text-muted">{item.why}</p>
    <label className="mt-3 block text-xs font-medium">{item.action === "task" ? "Editable task description" : "Editable suggestion"}<Textarea className="mt-1" aria-label={`Edit suggestion: ${item.title}`}
      value={draft} onChange={event => setDraft(event.target.value)} rows={3} maxLength={item.action === "question" ? 600 : item.action === "task" ? 1500 : 3000} /></label>
    {item.action === "task" && item.task && <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
      <div><h4 className="font-semibold">Proposed acceptance criteria</h4><ul className="mt-2 list-disc space-y-1 pl-4">{item.task.acceptance_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul></div>
      {!!item.task.steps.length && <div><h4 className="font-semibold">Proposed checklist</h4><ul className="mt-2 list-disc space-y-1 pl-4">{item.task.steps.map((step, index) => <li key={index}>{step}</li>)}</ul></div>}
      {!!item.task.dependencies.length && <p className="text-muted">Review {item.task.dependencies.length} existing task dependencies in the task editor.</p>}
    </div>}
    <details className="mt-2 text-xs text-muted"><summary>Supporting evidence</summary>
      {item.evidence.map((ref, index) => <blockquote key={index} className="mt-2 border-l-2 border-line pl-2"><strong>{ref.label}</strong><p className="mt-1 whitespace-pre-wrap break-words">{ref.quote}</p></blockquote>)}
    </details>
    <Feedback error={error} busy={busy} />
    {status === "drafted" ? <p role="status" className="mt-3 text-sm text-accent">
      {item.action === "scope" ? "Pending proposal saved. It is not included or priced until approved." : "Question draft saved privately. Review it before sharing."}
      <Link className="ml-2 underline" href={`/projects/${project}?tab=clarification${item.action === "scope" ? "&view=history" : ""}${entity ? `#${entity}` : ""}`}>Review draft</Link>
    </p> : <div className="mt-3 flex flex-wrap items-center gap-2">
      <Button type="button" variant="secondary" disabled={busy || !draft.trim()} onClick={() => use()}>
        {onUse ? "Use in this draft" : item.action === "question" ? "Add private question draft" : item.action === "scope" ? "Save scope proposal" :
          item.action === "task" ? "Review task draft" : item.action === "brief" ? "Use in brief editor" : item.action === "conflict" ? "Review this resolution" : "Save recommendation"}
      </Button>
      <Button type="button" variant="ghost" disabled={busy} onClick={() => use(true)}>Ignore</Button>
      {status === "used" && <span role="status" className="text-xs text-muted">Draft selected. Review and save it in the relevant workflow.</span>}
    </div>}
  </article>;
}

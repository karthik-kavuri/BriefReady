"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { Button } from "@/components/ui/primitives";
import { call, Feedback, Panel, useAction, useResource } from "./shared";

export interface Change {
  section: string;
  entity?: string;
  field: string | null;
  before: unknown;
  after: unknown;
}

export interface PersonalChange {
  id: string;
  number: number;
  title: string;
  sections: string[];
  created_at: string;
  reversible: boolean;
  reverted?: boolean;
  question_id?: string | null;
  actor_name?: string;
  reason?: string;
  operation?: string;
}

const dateLabel = (text: string) => new Date(text).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
const sectionLabel = (text: string) => text.replaceAll("_", " ").replace(/\b\w/g, letter => letter.toUpperCase());

function Value({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="text-muted">None</span>;
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return <span className="whitespace-pre-wrap break-words">{String(value)}</span>;
  }
  return <pre className="overflow-auto whitespace-pre-wrap break-words font-mono text-xs">{JSON.stringify(value, null, 2)}</pre>;
}

export function Changes({ changes }: { changes: Change[] }) {
  if (!changes.length) return <p className="text-sm text-muted">No project content would change.</p>;
  return <div className="space-y-2">{changes.map((row, index) => <article key={index} className="rounded-lg border border-line bg-white p-3">
    <h3 className="mb-2 break-words text-sm font-semibold">{sectionLabel(row.section)}{row.field ? ` · ${row.field.replaceAll("_", " ")}` : ""}</h3>
    <div className="grid gap-2 sm:grid-cols-2">
      <div className="rounded bg-red-50 p-2.5 text-xs text-red-900"><span className="mb-1 block font-semibold uppercase tracking-wide opacity-70">Before</span><Value value={row.before} /></div>
      <div className="rounded bg-green-50 p-2.5 text-xs text-green-900"><span className="mb-1 block font-semibold uppercase tracking-wide opacity-70">After</span><Value value={row.after} /></div>
    </div>
  </article>)}</div>;
}

export function PersonalChangeCard({ change, titleHref, answerHistoryHref, extraActions }: {
  change: PersonalChange;
  titleHref?: string;
  answerHistoryHref?: string;
  extraActions?: React.ReactNode;
}) {
  const title = change.title || `Personal change · Revision ${change.number}`;
  const heading = titleHref
    ? <Link className="font-semibold text-ink underline-offset-2 hover:underline" href={titleHref}>{title}</Link>
    : <h3 className="font-semibold text-ink">{title}</h3>;
  return <article className="br-sheet br-personal-change space-y-2">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        {heading}
        <p className="mt-1 text-xs text-muted">
          {change.actor_name ? `${change.actor_name} · ` : ""}Revision {change.number} · {dateLabel(change.created_at)}
        </p>
        {change.sections.length > 0 && <p className="mt-1 text-sm text-muted">{change.sections.map(sectionLabel).join(", ")}</p>}
        {change.reason && <p className="mt-1 break-words text-sm text-muted">{change.reason}</p>}
      </div>
      <div className="br-actions shrink-0">
        {answerHistoryHref && <Link className="text-sm font-medium text-accent underline-offset-2 hover:underline"
          href={answerHistoryHref}>Choose an earlier answer</Link>}
        {extraActions}
      </div>
    </div>
  </article>;
}

export function OwnerAnswerHistory({ api, questionId, back }: {
  api: string; questionId: string; back: string;
}) {
  const router = useRouter();
  const history = useResource<{
    question: { id: string; code: string; text: string };
    current_revision: string;
    can_set: boolean;
    items: { id: string; number: number; body: string; created_at: string; current: boolean }[];
  }>(`${api}/questions/${encodeURIComponent(questionId)}/answer-history/owner`);
  const action = useAction();
  const currentAnswer = history.data?.items.find(item => item.current)?.body;
  const restore = (revisionId: string) => action.run(async () => {
    if (!history.data) throw new Error("Answer history is not available. Reload before choosing a version.");
    await call(`${api}/questions/${encodeURIComponent(questionId)}/answer-history/${encodeURIComponent(revisionId)}/restore`,
      "POST", { current_revision: history.data.current_revision });
    router.push(back);
  });
  const answerHistory = history.data;
  return <Panel title="Answer history" back={back}
    intro="Only your earlier answers appear here. Choosing one saves it as a new project change; previous versions stay in history.">
    <Feedback error={history.error || action.error} busy={action.busy || (!history.data && !history.error)} />
    {history.error && <Button variant="ghost" onClick={history.load}>Retry answer history</Button>}
    {answerHistory && <>
      <div className="br-sheet mb-4"><p className="text-xs font-semibold uppercase tracking-wide text-muted">
        {answerHistory.question.code || "Project question"}
      </p><h2 className="mt-1 font-semibold">{answerHistory.question.text}</h2></div>
      {!answerHistory.can_set && <p role="status" className="mb-3 rounded-lg border border-line bg-bg/60 p-3 text-sm text-muted">
        The current answer belongs to the client. You can review your answer history, but cannot replace it.
      </p>}
      {!answerHistory.items.length && <p className="br-sheet text-sm text-muted">You have not saved an earlier answer to this question.</p>}
      <ol className="space-y-3">
        {answerHistory.items.map(item => <li className="br-sheet" key={item.id}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-muted">{new Date(item.created_at).toLocaleString()} · Revision {item.number}</p>
            {item.current && <span className="rounded-full bg-accent/10 px-2.5 py-1 text-xs font-medium text-accent">Current answer</span>}
          </div>
          <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-ink">{item.body}</p>
          {!item.current && item.body !== currentAnswer && answerHistory.can_set && <Button className="mt-3" variant="secondary" disabled={action.busy}
            onClick={() => void restore(item.id)}>Use this answer</Button>}
        </li>)}
      </ol>
    </>}
  </Panel>;
}

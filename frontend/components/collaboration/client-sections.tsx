"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React from "react";
import { RichDocument } from "@/components/rich-document";
import type { JSONContent } from "@tiptap/react";
import { ArrowUpRight, Check, CheckCircle2, Download, FileText, History, ListChecks, MessageSquare, Users } from "lucide-react";
import { Button, Input, Progress, Textarea } from "@/components/ui/primitives";
import { call, Feedback, Panel, Review, SharedProject, useAction, usePagedItems, useResource } from "./shared";
import { parseBriefText, richDocumentText } from "@/lib/brief-document";
import { cn } from "@/lib/utils";
import { QuestionsBoard } from "./questions";

export function ClientOverview({ project, root }: { project: SharedProject; root: string }) {
  const progress = Math.min(100, Math.max(0, project.progress ?? 0));
  const completedPhases = project.phases?.filter(phase => phase.progress === 100).length ?? 0;
  const openQuestions = project.questions?.filter(question => question.status === "open").length ?? 0;
  const briefStatus = project.shared_brief
    ? project.shared_brief.current ? "Current revision" : "Update pending"
    : project.brief_shared ? "Shared soon" : "Not shared";
  const canGroup = project.permissions.some(permission => ["chat", "activity", "comment", "reversal"].includes(permission));
  const summary = [
    { label: "Open questions", value: openQuestions, note: "Project questions waiting for your answer", icon: MessageSquare, visible: project.permissions.includes("answer") },
    { label: "Project brief", value: briefStatus, note: "Latest shared revision", icon: FileText, visible: project.permissions.includes("brief") },
    { label: "Completed phases", value: project.phases?.length ? `${completedPhases}/${project.phases.length}` : "—", note: "Implementation milestones", icon: ListChecks, visible: project.permissions.includes("progress") },
  ];
  const shortcuts = [
    { path: "questions", icon: MessageSquare, label: "Questions", detail: openQuestions ? `${openQuestions} open questions` : "Answer shared project questions", visible: project.permissions.includes("answer") },
    { path: "brief", icon: FileText, label: "Project brief", detail: briefStatus === "Not shared" ? "Waiting for the freelancer to share a brief" : briefStatus, visible: project.permissions.includes("brief") },
    { path: "progress", icon: ListChecks, label: "Project progress", detail: project.phases?.length ? `${project.phases.length} implementation phases` : "Track shared milestones", visible: project.progress !== undefined },
    { path: "group", icon: Users, label: "Project group", detail: "Messages and shared activity", visible: canGroup },
  ];
  return <Panel title={project.name} intro={project.freelancer}>
    {project.progress !== undefined && <section className="client-overview-progress" aria-label="Implementation progress">
      <div className="client-overview-progress-copy">
        <p className="client-eyebrow">PROJECT DELIVERY</p>
        <h2>Implementation progress</h2>
        <p>Progress shared by your freelancer across the project.</p>
        <Progress value={progress} />
      </div>
      <div className="client-progress-orbit" role="img" aria-label={`${progress}% complete`}
        style={{ background: `conic-gradient(rgb(var(--accent)) ${progress}%, rgb(var(--line)) ${progress}%)` }}>
        <span>{progress}%</span>
      </div>
    </section>}
    <dl className="client-overview-summary" aria-label="Project summary">
      {summary.filter(item => item.visible).map(({ label, value, note, icon: Icon }) => <div className="client-overview-stat" key={label}>
        <dt><Icon size={15} aria-hidden="true" />{label}</dt>
        <dd>{value}<small>{note}</small></dd>
      </div>)}
    </dl>
    <div className="client-overview-heading"><div><h2>Project spaces</h2><p>Open a shared area to continue.</p></div></div>
    <div className="br-client-shortcuts">{shortcuts.filter(row => row.visible).map(({ path, icon: Icon, label, detail }) =>
      <Link className="br-sheet br-linked client-shortcut" key={path} href={`${root}/${path}`}>
        <span className="client-shortcut-icon"><Icon size={18} aria-hidden="true" /></span>
        <span className="client-shortcut-copy"><strong>{label}</strong><small>{detail}</small></span>
        <ArrowUpRight className="client-shortcut-arrow" size={16} aria-hidden="true" />
      </Link>)}</div>
  </Panel>;
}

export function ClientQuestions({ project, api, root, refreshProject }: { project: SharedProject; api: string; root: string; refreshProject: () => Promise<void> }) {
  const questions = project.questions ?? [];
  const reviews = useResource<{ items: Review[] }>(`${api}/reviews`);
  return <Panel title="Questions" intro="Answer shared project questions and keep your decisions visible to your freelancer.">
    <Feedback error={reviews.error} busy={!reviews.data && !reviews.error} />
    {reviews.error && <Button variant="ghost" onClick={reviews.load}>Retry submissions</Button>}
    <QuestionsBoard
      mode="client"
      root={root}
      questions={questions}
      api={api}
      suggestionRevision={project.suggestion_revision}
      onRefresh={async () => { await Promise.all([reviews.load(), refreshProject()]); }}
    />
  </Panel>;
}

export function ClientAnswerHistory({ api, root, questionId }: {
  api: string; root: string; questionId: string;
}) {
  const history = useResource<{
    question: { id: string; code: string; text: string };
    items: { id: string; number: number; body: string; created_at: string; current: boolean }[];
  }>(`${api}/questions/${encodeURIComponent(questionId)}/answer-history`);
  const answerHistory = history.data;
  return <Panel title="Answer history" back={`${root}/questions`}
    intro="Only your past answers appear here. This history is read-only; submit an updated answer from Questions & responses.">
    <Feedback error={history.error} busy={!history.data && !history.error} />
    {history.error && <Button variant="ghost" onClick={history.load}>Retry answer history</Button>}
    {answerHistory && <>
      <div className="br-sheet mb-4"><p className="text-xs font-semibold uppercase tracking-wide text-muted">
        {answerHistory.question.code || "Project question"}
      </p><h2 className="mt-1 font-semibold">{answerHistory.question.text}</h2></div>
      {!answerHistory.items.length && <p className="br-sheet text-sm text-muted">You have not submitted an answer to this question yet.</p>}
      <ol className="space-y-3">
        {answerHistory.items.map(item => <li className="br-sheet" key={item.id}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-muted">Version {item.number} · {new Date(item.created_at).toLocaleString()}</p>
            {item.current && <span className="rounded-full bg-accent/10 px-2.5 py-1 text-xs font-medium text-accent">Current answer</span>}
          </div>
          <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-ink">{item.body}</p>
        </li>)}
      </ol>
    </>}
  </Panel>;
}

export function ClientBrief({ project, api, refresh }: { project: SharedProject; api: string; refresh: () => Promise<void> }) {
  const brief = project.shared_brief;
  const history = usePagedItems<SharedHistoryItem>(brief ? `${api}/brief/history` : null);
  const approval = useAction();
  const correction = useAction();
  const [confirmed, setConfirmed] = React.useState(false);
  const [correctionText, setCorrectionText] = React.useState("");
  const [approvedMessage, setApprovedMessage] = React.useState("");
  const [correctionMessage, setCorrectionMessage] = React.useState("");
  const [downloading, setDownloading] = React.useState(false);

  const downloadPdfText = async (text: string, title = project.name) => {
    setDownloading(true);
    try {
      const { downloadBriefPdf } = await import("@/lib/brief-pdf");
      await downloadBriefPdf(text, title);
    } finally {
      setDownloading(false);
    }
  };
  const rowTitle = (row: { document?: JSONContent | null; body: string }) => {
    if (!row.document) return project.name;
    const heading = row.document.content?.find((node) => node.type === "heading")?.content?.[0]?.text;
    return heading || project.name;
  };
  const downloadPdf = async () => {
    if (!brief) return;
    await downloadPdfText(brief.document ? richDocumentText(brief.document) : brief.body, rowTitle(brief));
  };

  if (!brief) {
    return <Panel title="Project brief">
      <div className="br-sheet">
        <h2 className="font-semibold text-ink">No shared brief yet</h2>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          The freelancer has not shared the project brief with this workspace. When sharing is enabled, the latest saved
          revision will appear here automatically.
        </p>
      </div>
    </Panel>;
  }

  const myStatus = brief.my_status ?? (brief.current ? "awaiting" : null);
  const personalStatus = myStatus === "approved" ? "You approved this revision"
    : myStatus === "changes_requested" ? "Changes requested — awaiting an updated brief"
      : myStatus === "awaiting" ? "Awaiting your review"
        : "View only for this revision";
  const statusTone = myStatus === "approved" ? "accent" : myStatus === "changes_requested" ? "warn" : "neutral";
  const revisionLabel = brief.number ? `Revision ${brief.number}` : `Revision ${brief.revision.slice(0, 12)}`;
  const otherRevisions = history.items.filter((row) => row.id !== brief.id);

  return <Panel title="Project brief" intro="This is the exact saved brief your freelancer maintains. Everyone authorized sees the same document and current revision.">
    <div className="space-y-3">
      <div className="br-sheet flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-muted">{revisionLabel} · {brief.current ? "Current" : "Update pending"}</p>
          <p className="mt-1 text-sm text-ink">
            {brief.published_at ? `Shared ${new Date(brief.published_at).toLocaleString()}` : "Shared with authorized clients"}
          </p>
          <p className="mt-2 flex items-center gap-2 text-sm text-ink">
            <span>Your status:</span>
            <span className={cn("inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium", statusTone === "accent"
              ? "border-accent/25 bg-accent/10 text-accent"
              : statusTone === "warn" ? "border-warn/25 bg-warn/10 text-warn" : "border-line bg-raised text-muted")}>
              {personalStatus}
            </span>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" loading={downloading} onClick={() => void downloadPdf()}>
            <Download className="h-3.5 w-3.5" /> Download PDF
          </Button>
          <Button size="sm" variant="ghost" aria-label="Refresh brief" onClick={() => void Promise.all([refresh(), history.load()])}>
            Refresh
          </Button>
        </div>
      </div>

      <article className="br-sheet overflow-hidden p-0" aria-label="Current shared brief">
        {brief.document ? <RichDocument document={brief.document} /> : <ClientBriefPreview text={brief.body} projectName={project.name} />}
      </article>

      {!brief.current ? <p role="status" className="br-sheet text-sm text-muted">
        A newer saved brief is being published. You will see the latest revision automatically; approvals always apply to
        the exact current revision.
      </p> : null}

      {brief.current && (brief.can_approve || brief.can_request_revision) ? <section className="br-sheet space-y-4" aria-label="Respond to this brief revision">
        {brief.can_approve ? <div>
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-accent" />
            <h2 className="font-semibold text-ink">Approve Brief</h2>
          </div>
          <p className="mt-1 text-sm text-muted">Your approval is recorded for {revisionLabel} only. Any later content change requires a fresh approval.</p>
          <label className="mt-3 flex min-h-9 items-center gap-2 text-sm">
            <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
            I approve this exact brief revision
          </label>
          <Button className="mt-2" variant="primary" disabled={!confirmed || approval.busy} loading={approval.busy}
            onClick={() => {
              setApprovedMessage("");
              void approval.run(async () => {
                await call(`${api}/reviews`, "POST", {
                  kind: "approval", body: "Approved this brief revision.", entity_id: brief.id, revision: brief.revision,
                });
                setConfirmed(false);
                setApprovedMessage("Approved. Your decision is recorded for this revision.");
                await refresh();
              });
            }}>
            Approve Brief
          </Button>
          <Feedback error={approval.error} busy={approval.busy && !approval.error} saved={approvedMessage} />
        </div> : null}

        {brief.can_request_revision ? <div className={cn(brief.can_approve && "border-t border-line pt-4")}>
          <h2 className="font-semibold text-ink">Request Corrections</h2>
          <p className="mt-1 text-sm text-muted">Describe what needs to change. Your request is attributed to you and this revision for the freelancer to review.</p>
          <label className="mt-3 block text-sm">Correction request
            <Textarea className="mt-1" rows={3} maxLength={2000} value={correctionText}
              onChange={(event) => { setCorrectionText(event.target.value); setCorrectionMessage(""); }}
              placeholder="Tell your freelancer what needs to change in this brief…" />
          </label>
          <Button className="mt-2" variant="secondary" disabled={!correctionText.trim() || correction.busy} loading={correction.busy}
            onClick={() => {
              setCorrectionMessage("");
              void correction.run(async () => {
                await call(`${api}/reviews`, "POST", {
                  kind: "revision", body: correctionText.trim(), entity_id: brief.id, revision: brief.revision,
                });
                setCorrectionText("");
                setCorrectionMessage("Correction request sent for freelancer review.");
                await refresh();
              });
            }}>
            Request Corrections
          </Button>
          <Feedback error={correction.error} busy={correction.busy && !correction.error} saved={correctionMessage} />
        </div> : null}
      </section> : null}

      {myStatus === "changes_requested" ? <p className="br-sheet text-sm text-muted" role="status">
        You have requested corrections to this revision. The freelancer will review your request; a new revision will require fresh approval.
      </p> : null}

      <section className="br-sheet space-y-3" aria-label="Brief approval and revision history">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-faint" />
          <h2 className="font-semibold text-ink">Approval and revision history</h2>
        </div>
        <p className="text-sm text-muted">Previous revisions are view-only. Contact your freelancer if you need a change.</p>
        {history.error ? <Feedback error={history.error} /> : null}
        {history.loading ? <p className="text-sm text-muted" role="status">Loading history…</p> : otherRevisions.length ? (
          <>
            <p className="text-xs text-muted">Showing {otherRevisions.length} of {Math.max(0, history.total - (history.items.some(row => row.id === brief.id) ? 1 : 0))} previous revisions</p>
            <div className="max-h-[34rem] space-y-2 overflow-y-auto pr-1">
              {otherRevisions.map((row) => <details key={row.id} className="rounded-lg border border-line bg-white p-3">
                <summary className="cursor-pointer text-sm font-medium text-ink">
                  Revision {row.number ?? row.revision.slice(0, 12)} · {new Date(row.created_at).toLocaleString()} · {row.approvals.length}/{row.required} approvals
                </summary>
                <div className="mt-3 max-h-72 overflow-y-auto rounded-lg border border-line p-3">
                  {row.document ? <RichDocument document={row.document} /> : <ClientBriefPreview text={row.body} projectName={project.name} />}
                </div>
                {row.document && <div className="mt-2">
                  <Button size="sm" variant="ghost" loading={downloading} onClick={() => void downloadPdfText(richDocumentText(row.document!), rowTitle(row))}>
                    Download PDF
                  </Button>
                </div>}
                {row.approvals.length ? <div className="mt-2 max-h-24 space-y-1 overflow-y-auto">
                  {row.approvals.map((approvalRow) => <p key={`${approvalRow.id ?? approvalRow.name}-${approvalRow.date}`} className="text-xs text-muted">
                    {approvalRow.name} — Approved · {new Date(approvalRow.date).toLocaleString()}
                  </p>)}
                </div> : <p className="mt-2 text-xs text-muted">No approvals were recorded for this revision.</p>}
              </details>)}
            </div>
            {history.hasMore ? <Button variant="secondary" size="sm" className="w-full"
              loading={history.loadingMore} onClick={() => void history.loadMore()}>Load older revisions</Button> : null}
          </>
        ) : <p className="text-sm text-muted">This is the first shared revision. Earlier revisions and approvals will be preserved here.</p>}
      </section>
    </div>
  </Panel>;
}

interface SharedHistoryItem {
  id: string;
  number: number | null;
  revision: string;
  body: string;
  document?: JSONContent | null;
  created_at: string;
  required: number;
  approvals: { id?: string; actor_id?: string; name: string; date: string }[];
}

function ClientBriefPreview({ text, projectName }: { text: string; projectName: string }) {
  const document = parseBriefText(text, projectName);
  return (
    <article className="bg-white px-5 pb-7 pt-7 text-ink sm:px-8 sm:pb-9 sm:pt-9">
      <header className="border-b border-line pb-5">
        <h3 className="break-words font-serif text-2xl leading-tight sm:text-4xl">{document.title}</h3>
        {Object.entries(document.facts).map(([label, value]) => (
          <p key={label} className="mt-2 text-sm text-muted">{label}: {value}</p>
        ))}
      </header>
      {document.groups.map((section, index) => {
        const ordered = section.lines.every((line) => /^\d+\. /.test(line));
        const bulleted = section.lines.every((line) => line.startsWith("- "));
        const checklist = bulleted && section.lines.every((line) => /^- \[([ x])\] /.test(line));
        const List = ordered ? "ol" : "ul";
        return (
          <section key={index} className="mt-6 break-words text-sm leading-relaxed">
            <h4 className="mb-2 font-semibold text-ink">{section.heading}</h4>
            {section.table ? (
              <table className="w-full table-fixed border-collapse text-left">
                <thead className="bg-raised">
                  <tr>{section.table[0].map((cell, i) => <th key={i} scope="col" className="border border-line px-3 py-2 font-medium">{cell}</th>)}</tr>
                </thead>
                <tbody className="text-muted">
                  {section.table.slice(1).map((row, i) => (
                    <tr key={i}>{row.map((cell, j) => <td key={j} className="border border-line px-3 py-2">{cell}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            ) : checklist ? (
              <ul className="space-y-1.5 text-muted">
                {section.lines.map((line, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-1 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-sm border border-line-strong text-accent">
                      <span className="sr-only">{line.startsWith("- [x]") ? "Done: " : "Open: "}</span>
                      {line.startsWith("- [x]") && <Check className="h-3 w-3" aria-hidden />}
                    </span>
                    {line.slice(6)}
                  </li>
                ))}
              </ul>
            ) : ordered || bulleted ? (
              <List className={cn("space-y-1.5 pl-5 text-muted", ordered ? "list-decimal" : "list-disc")}
                start={ordered ? Number(section.lines[0].split(".")[0]) : undefined}>
                {section.lines.map((line, i) => <li key={i}>{line.replace(/^(?:-|\d+\.) /, "")}</li>)}
              </List>
            ) : (
              <div className="space-y-2 text-muted">
                {section.lines.map((line, i) => <p key={i}>{line}</p>)}
              </div>
            )}
          </section>
        );
      })}
    </article>
  );
}

export function ConnectionSettings({ project, id, remove = false }: { project: SharedProject; id: string; remove?: boolean }) {
  const router = useRouter();
  const [name, setName] = React.useState(project.name);
  const [freelancer, setFreelancer] = React.useState(project.freelancer);
  const [saved, setSaved] = React.useState("");
  const action = useAction();
  const root = `/clients/${id}`;
  return <Panel title={remove ? "Remove project connection" : "Project settings"} back={remove ? `${root}/settings` : root}>
    <form className="br-sheet br-form" onSubmit={e => { e.preventDefault(); void action.run(async () => {
      if (remove) { await call(`/client/projects/${id}`, "DELETE"); router.push("/clients"); return; }
      await call(`/client/projects/${id}/settings`, "PATCH", { project_label: name, freelancer_label: freelancer }); setSaved("Project labels saved.");
    }); }}>
      {remove ? <p>This removes {project.name} from your dashboard. The shared project and its history remain available to other group members.</p> :
        <><label>Personal project name<Input value={name} onChange={e => setName(e.target.value)} maxLength={200} /></label>
          <label>Personal freelancer name<Input value={freelancer} onChange={e => setFreelancer(e.target.value)} maxLength={200} /></label>
          <p className="text-sm text-muted">Membership active</p></>}
      <Feedback error={action.error} busy={action.busy} saved={saved} />
      <div className="br-actions"><Link href={remove ? `${root}/settings` : root}>Cancel</Link>
        <Button variant={remove ? "danger" : "primary"} type="submit" disabled={action.busy}>{remove ? "Remove connection" : "Save labels"}</Button></div>
      {!remove && <div className="br-actions"><Link href={`/clients/connect?reconnect=${id}`} target="_blank" rel="noopener">Reconnect credentials</Link>
        <Link className="text-danger" target="_blank" rel="noopener" href={`${root}/settings/remove`}>Remove project connection</Link></div>}
    </form>
  </Panel>;
}

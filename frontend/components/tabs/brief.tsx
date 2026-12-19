"use client";

import Link from "next/link";
import * as React from "react";
import { createPortal } from "react-dom";
import { useRouter, useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import {
  Check,
  CheckCircle2,
  Download,
  Eye,
  EyeOff,
  FileText,
  History,
  LoaderCircle,
  Pencil,
  RotateCcw,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import type { JSONContent } from "@tiptap/react";
import { RichDocument } from "@/components/rich-document";
import { CopyButton, EmptyState } from "@/components/bits";
import { briefEditorDocument, briefText, parseBriefText, richDocumentText } from "@/lib/brief-document";
import { api, ApiError } from "@/lib/api";
import type { BriefSections, EvidenceSuggestion, Project } from "@/lib/types";
import { cn, dateLabel } from "@/lib/utils";
import { BrandLoader } from "@/components/brand-loader";
import { Badge, Button, Card, Input, SectionLabel, Textarea } from "@/components/ui/primitives";
import { Alert } from "@/components/bits";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";
import { usePagedItems, useResource, type SharedProject } from "@/components/collaboration/shared";
import { EvidenceSuggestions, suggestionLabels } from "@/components/evidence-suggestions";

const BriefEditor = dynamic(
  () => import("@/components/brief-editor").then((m) => m.BriefEditor),
  { ssr: false, loading: () => <BrandLoader inline label="Opening document editor…" /> },
);

const COPY_SECTIONS: { key: keyof BriefSections; label: string }[] = [
  { key: "title", label: "Brief title" },
  { key: "deadline", label: "Deadline" },
  { key: "budget", label: "Budget" },
  { key: "hosting", label: "Hosting" },
  { key: "content_ownership", label: "Content ownership" },
  { key: "acceptance_criteria", label: "What to show at sign-off" },
  { key: "definition_of_done", label: "What to hand over" },
];

interface SharedHistoryItem {
  id: string;
  number: number | null;
  revision: string;
  body: string;
  created_at: string;
  document?: JSONContent | null;
  required: number;
  current: boolean;
  shared: boolean;
  approvals: { id?: string; actor_id?: string; name: string; date: string }[];
}

type SaveState = { kind: "idle" | "saving" | "saved" | "error"; text: string };

const approvalLabel: Record<string, string> = {
  approved: "Approved",
  awaiting: "Awaiting review",
  changes_requested: "Changes requested",
};
const approvalTone: Record<string, "accent" | "neutral" | "warn"> = {
  approved: "accent",
  awaiting: "neutral",
  changes_requested: "warn",
};

export function BriefTab({ project, onChange, section }: {
  project: Project;
  onChange: (p: Project) => void;
  section: "main" | "approvals" | "history";
}) {
  const { push } = useToast();
  const params = useSearchParams();
  const router = useRouter();
  const briefHref = `/projects/${project.id}?tab=brief`;
  const documentHeading = React.useRef<HTMLDivElement>(null);
  const focusRestoredDocument = React.useRef(false);
  const suggestionId = params.get("suggestion");
  const suggestion = useResource<EvidenceSuggestion>(suggestionId ? `/projects/${project.id}/suggestions/${suggestionId}` : null);
  const ownerApi = `/collaboration/owner/${project.id}`;
  const sharedResource = useResource<SharedProject>(`${ownerApi}/project`);
  const draftResource = useResource<{ body: string; document: JSONContent | null; revision: string }>(
    `${ownerApi}/brief/draft`,
  );
  const history = usePagedItems<SharedHistoryItem>(
    section === "history" ? `${ownerApi}/brief/history` : null,
  );
  const sectionNotifications = useResource<{ brief_history?: number; brief_approvals?: number }>(
    `${ownerApi}/notifications`,
  );
  const appliedSuggestion = React.useRef("");
  const editorDraft = React.useRef<{ doc: JSONContent; text: string } | null>(null);

  const [editing, setEditing] = React.useState<string | null>(null);
  const [draft, setDraft] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [saveState, setSaveState] = React.useState<SaveState>({ kind: "idle", text: "" });
  const [sharing, setSharing] = React.useState(false);
  const [restorePending, setRestorePending] = React.useState<SharedHistoryItem | null>(null);
  const [deletePending, setDeletePending] = React.useState<SharedHistoryItem | null>(null);
  const [revisionBusy, setRevisionBusy] = React.useState<{ id: string; action: "share" | "delete" } | null>(null);
  const [revisionError, setRevisionError] = React.useState("");
  const [revisionNotice, setRevisionNotice] = React.useState("");
  const [approvalSearch, setApprovalSearch] = React.useState("");
  const [approvalFilter, setApprovalFilter] = React.useState("all");
  const [downloading, setDownloading] = React.useState(false);
  const [documentEditing, setDocumentEditing] = React.useState(false);
  const [documentSuggestOpen, setDocumentSuggestOpen] = React.useState(false);
  const [previewSuggested, setPreviewSuggested] = React.useState(false);
  const [acknowledgedRebuildId, setAcknowledgedRebuildId] = React.useState<string | null>(null);
  const [editorKey, setEditorKey] = React.useState(0);
  const [suggestedDocument, setSuggestedDocument] = React.useState<JSONContent>();
  const [helperQuestion, setHelperQuestion] = React.useState("");
  const [helperTurns, setHelperTurns] = React.useState<{
    role: "user" | "assistant";
    content: string;
    assessment?: "supported" | "partly_supported" | "contradicted" | "not_enough_information";
    evidence?: { reference: string; label: string; content: string }[];
  }[]>([]);
  const [helperBusy, setHelperBusy] = React.useState(false);
  const [helperError, setHelperError] = React.useState("");

  const brief = project.brief;
  const sections = (brief?.sections ?? {}) as BriefSections;
  const edited = brief?.edited_fields ?? [];
  const shared = sharedResource.data?.shared_brief ?? null;
  const isShared = sharedResource.data?.brief_shared ?? project.brief_shared ?? false;
  const currentRevision = sharedResource.data?.brief_revision || draftResource.data?.revision || "";
  const documentText = brief ? briefText(sections, project.name, project) : "";
  const canonicalDocument = draftResource.data?.document ?? (sections.rich_document as JSONContent | undefined);
  const canonicalBody = draftResource.data?.body || documentText;
  const canonicalText = canonicalDocument ? richDocumentText(canonicalDocument) : canonicalBody;
  const initialDocument: JSONContent = canonicalDocument ?? briefEditorDocument(canonicalText || project.name);
  const reloadOwner = React.useCallback(async () => {
    const updated = await api.getProject(project.id);
    onChange(updated);
    await Promise.all([sharedResource.load(), draftResource.load(), history.load()]);
  }, [project.id, onChange, sharedResource, draftResource, history]);

  const reportSaveError = React.useCallback(async (error: unknown, fallback: string) => {
    if (error instanceof ApiError && error.status === 409) {
      setSaveState({ kind: "error", text: "This brief changed in another session. Reloading the latest saved version." });
      await reloadOwner();
      return;
    }
    const detail = error instanceof Error ? error.message : fallback;
    setSaveState({ kind: "error", text: detail });
    push({ title: fallback, description: detail, tone: "error" });
  }, [push, reloadOwner]);

  const reportRevisionError = React.useCallback(async (error: unknown, fallback: string) => {
    if (error instanceof ApiError && [404, 409].includes(error.status)) {
      setRevisionError("This revision changed in another session. Reloading Brief History.");
      await reloadOwner();
      return;
    }
    const detail = error instanceof Error ? error.message : fallback;
    setRevisionError(detail);
    push({ title: fallback, description: detail, tone: "error" });
  }, [push, reloadOwner]);

  const toggleRevisionSharing = async (row: SharedHistoryItem) => {
    setRevisionBusy({ id: row.id, action: "share" });
    setRevisionError("");
    setRevisionNotice("");
    try {
      await api.setBriefRevisionSharing(project.id, row.id, !row.shared);
      await reloadOwner();
      const label = row.number ?? row.revision.slice(0, 12);
      if (row.shared) {
        setRevisionNotice(`Revision ${label} is no longer shared with clients.`);
        push({
          title: "Revision hidden from clients",
          description: "Clients now see the newest remaining shared revision, or no brief if none remain shared.",
          tone: "success",
        });
      } else {
        setRevisionNotice(`Revision ${label} is now shared with clients.`);
        push({
          title: "Revision shared with clients",
          description: "Clients can open this revision in Brief History. The newest shared revision is always current.",
          tone: "success",
        });
      }
    } catch (error) {
      await reportRevisionError(error, "Could not change revision sharing");
    } finally {
      setRevisionBusy(null);
    }
  };

  const deleteRevision = async (row: SharedHistoryItem) => {
    setRevisionBusy({ id: row.id, action: "delete" });
    setRevisionError("");
    setRevisionNotice("");
    try {
      await api.deleteBriefRevision(project.id, row.id);
      setDeletePending(null);
      await reloadOwner();
      const label = row.number ?? row.revision.slice(0, 12);
      setRevisionNotice(`Revision ${label} was deleted from Brief History.`);
      push({
        title: "Revision deleted",
        description: `Revision ${label} is no longer available to clients. Other revisions and approvals are unchanged.`,
        tone: "success",
      });
    } catch (error) {
      setDeletePending(null);
      await reportRevisionError(error, "Could not delete revision");
    } finally {
      setRevisionBusy(null);
    }
  };

  const askBriefHelper = async () => {
    const question = helperQuestion.trim();
    if (!question || helperBusy) return;
    setHelperQuestion("");
    setHelperError("");
    setHelperBusy(true);
    setHelperTurns((turns) => [...turns, { role: "user", content: question }]);
    try {
      const historyTurns = helperTurns.slice(-6).map(({ role, content }) => ({ role, content }));
      const answer = await api.askBrief(project.id, question, historyTurns);
      setHelperTurns((turns) => [...turns, {
        role: "assistant", content: answer.answer, assessment: answer.assessment, evidence: answer.evidence,
      }]);
    } catch (error) {
      setHelperError(error instanceof Error ? error.message : "The AI helper could not answer. Please try again.");
    } finally {
      setHelperBusy(false);
    }
  };

  const downloadPdf = async (text = canonicalText) => {
    setDownloading(true);
    try {
      const { downloadBriefPdf } = await import("@/lib/brief-pdf");
      await downloadBriefPdf(text, String(sections.title || project.name));
    } catch (error) {
      push({
        title: "PDF download stopped",
        description: error instanceof Error ? error.message : "Please try again.",
        tone: "error",
      });
    } finally {
      setDownloading(false);
    }
  };

  const save = async (key: string) => {
    setSaving(true);
    setSaveState({ kind: "saving", text: "Saving…" });
    try {
      await api.updateBrief(project.id, { [key]: draft }, [key], currentRevision || undefined);
      onChange(await api.getProject(project.id));
      await Promise.all([sharedResource.load(), draftResource.load(), history.load()]);
      setEditing(null);
      setSaveState({ kind: "saved", text: "Saved — changes sync automatically for authorized clients." });
      push({ title: "Section saved", tone: "success" });
    } catch (error) {
      await reportSaveError(error, "Could not save section");
    } finally {
      setSaving(false);
    }
  };

  React.useEffect(() => {
    const item = suggestion.data;
    if (!item || item.action !== "brief" || appliedSuggestion.current === item.id) return;
    appliedSuggestion.current = item.id;
    const text = item.edited_text || item.draft;
    const addition = briefEditorDocument(`${suggestionLabels[item.classification]} — draft for review\n${text}`);
    const existing = editorDraft.current?.doc ?? initialDocument;
    editorDraft.current = null;
    setSuggestedDocument({ ...existing, content: [...(existing.content || []), ...(addition.content || [])] });
    setDocumentEditing(true);
    setEditorKey((value) => value + 1);
    // Apply each selected draft once, preserving the current editor content.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [suggestion.data]);

  const applyBriefSuggestion = (text: string, item: EvidenceSuggestion) => {
    const addition = briefEditorDocument(`${suggestionLabels[item.classification]} — draft for review\n${text}`);
    const existing = editorDraft.current?.doc ?? suggestedDocument ?? initialDocument;
    editorDraft.current = null;
    setSuggestedDocument({ ...existing, content: [...(existing.content || []), ...(addition.content || [])] });
    setDocumentEditing(true);
    setEditorKey((value) => value + 1);
  };

  const saveDocument = async (doc: JSONContent, text: string) => {
    setSaving(true);
    setSaveState({ kind: "saving", text: "Saving document…" });
    try {
      await api.updateBrief(
        project.id,
        { rich_document: doc, rich_document_text: text },
        ["rich_document", "rich_document_text"],
        currentRevision || undefined,
      );
      setDocumentEditing(false);
      setSuggestedDocument(undefined);
      setSaveState({ kind: "saved", text: "Saved — changes sync automatically for authorized clients." });
      push({ title: "Brief saved", tone: "success" });
      await reloadOwner();
    } catch (error) {
      await reportSaveError(error, "Could not save brief");
    } finally {
      setSaving(false);
    }
  };

  const loadSharedRevision = (row: SharedHistoryItem) => {
    setRestorePending(null);
    editorDraft.current = null;
    setSuggestedDocument(row.document ?? briefEditorDocument(row.body));
    setDocumentEditing(true);
    setEditorKey((value) => value + 1);
    setSaveState({
      kind: "idle",
      text: `Revision ${row.number ?? row.revision.slice(0, 12)} loaded into the editor. Save to apply it.`,
    });
    focusRestoredDocument.current = true;
    router.push(briefHref, { scroll: false });
  };

  React.useEffect(() => {
    if (section === "main" && focusRestoredDocument.current) {
      focusRestoredDocument.current = false;
      documentHeading.current?.focus();
    }
  }, [section]);

  const toggleSharing = async () => {
    setSharing(true);
    try {
      const updated = await api.setBriefSharing(project.id, !isShared);
      onChange(updated);
      setSaveState({
        kind: "saved",
        text: isShared ? "Sharing disabled. Clients can no longer open this brief." : "Sharing enabled. Clients see the latest saved revision automatically.",
      });
      push({
        title: isShared ? "Brief sharing disabled" : "Brief sharing enabled",
        tone: "success",
      });
      await Promise.all([sharedResource.load(), draftResource.load(), history.load()]);
    } catch (error) {
      await reportSaveError(error, "Could not change sharing");
    } finally {
      setSharing(false);
    }
  };

  const summary = shared?.approval_summary ?? [];
  const approvalRows = summary.filter(row => {
    const matchesName = row.name.toLowerCase().includes(approvalSearch.trim().toLowerCase());
    return matchesName && (approvalFilter === "all" || row.status === approvalFilter);
  });
  const statusText = saveState.text || (documentEditing ? "Editing — remember to save your document." : "All saved changes sync automatically.");
  const historyItems = history.items;
  const pendingBudget = project.conflicts.find(conflict => conflict.field === "budget" && conflict.status === "open");
  const revisionLabel = shared?.number ? `Revision ${shared.number}` : shared?.revision ? `Revision ${shared.revision.slice(0, 12)}` : "";
  const rebuilding = project.operation?.kind === "refresh_brief"
    && ["queued", "running"].includes(project.operation.status);
  const completedRebuildId = project.operation?.kind === "refresh_brief"
    && project.operation.status === "done"
    && sections.suggested_document?.rich_document
    ? project.operation.id ?? null
    : null;
  const showRebuildSuccess = Boolean(completedRebuildId && acknowledgedRebuildId !== completedRebuildId);

  React.useEffect(() => {
    if (!completedRebuildId) return;
    try {
      if (window.localStorage.getItem(`briefready:rebuild-ack:${project.id}`) === completedRebuildId) {
        setAcknowledgedRebuildId(completedRebuildId);
      }
    } catch (error) {
      push({
        title: "Success screen may return after refresh",
        description: error instanceof Error ? error.message : "This browser could not save the acknowledgement.",
        tone: "error",
      });
    }
  }, [completedRebuildId, project.id, push]);

  const acknowledgeRebuild = () => {
    if (!completedRebuildId) return;
    try {
      window.localStorage.setItem(`briefready:rebuild-ack:${project.id}`, completedRebuildId);
    } catch (error) {
      push({
        title: "Success screen may return after refresh",
        description: error instanceof Error ? error.message : "This browser could not save the acknowledgement.",
        tone: "error",
      });
    }
    setAcknowledgedRebuildId(completedRebuildId);
  };

  return (
    <div className="studio-brief">
      <nav className="studio-brief-views" aria-label="Project Brief views">
        {([
          { id: "main", label: "Document", icon: FileText, unread: 0 },
          { id: "approvals", label: "Client Approvals", icon: CheckCircle2, unread: sectionNotifications.data?.brief_approvals },
          { id: "history", label: "Brief History", icon: History, unread: sectionNotifications.data?.brief_history },
        ] as const).map(({ id, label, icon: Icon, unread }) => (
          <Link key={id} href={id === "main" ? briefHref : `${briefHref}&view=${id}`}
            aria-current={section === id ? "page" : undefined}
            aria-label={(unread ?? 0) > 0 ? `${label}, unread updates` : undefined} scroll={false}>
            <Icon size={16} aria-hidden="true" />{label}
            {(unread ?? 0) > 0 && <span className="br-unread-dot" aria-hidden="true" />}
          </Link>
        ))}
      </nav>
      <div hidden={section !== "main"} className="studio-brief-main-view" aria-busy={rebuilding}>
      {(rebuilding || showRebuildSuccess) && typeof document !== "undefined" && createPortal(<div
        className="studio-brief-generation-overlay"
        role={showRebuildSuccess ? "dialog" : "status"}
        aria-modal={showRebuildSuccess || undefined}
        aria-labelledby="brief-rebuild-overlay-title"
        aria-live={rebuilding ? "polite" : undefined}
      >
        <div className="studio-brief-generation-card">
          {rebuilding ? (
            <>
              <LoaderCircle className="studio-brief-generation-spinner" size={30} aria-hidden="true" />
              <h2 id="brief-rebuild-overlay-title">Generating your updated brief</h2>
              <p>{project.operation?.message || "Reviewing the latest project facts and rebuilding the draft."}</p>
              <small>Your current draft is safe. Progress is saved, so you can refresh this page while it runs.</small>
            </>
          ) : (
            <>
              <CheckCircle2 className="studio-brief-generation-success" size={32} aria-hidden="true" />
              <h2 id="brief-rebuild-overlay-title">New draft generated successfully</h2>
              <p>Your updated draft is ready. Choose whether to use it or keep your previous brief.</p>
              <Button autoFocus onClick={acknowledgeRebuild}>Okay</Button>
            </>
          )}
        </div>
      </div>, document.body)}
      <div aria-hidden={rebuilding || showRebuildSuccess || undefined} inert={rebuilding || showRebuildSuccess}>
      {!brief ? <EmptyState icon={FileText} title="No brief yet"
        description="Analyse the client request to create a draft brief." /> :
      <div className="workspace-columns studio-brief-layout grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0 space-y-3">
        <Card className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <SectionLabel>Project brief</SectionLabel>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-ink">
              <span className="font-medium">One live brief for every authorized client</span>
              {isShared ? <Badge tone="accent">Shared</Badge> : <Badge>Private draft</Badge>}
              {shared?.fully_approved ? <Badge tone="accent">Fully approved</Badge> : null}
            </p>
            <p role="status" aria-live="polite" className={cn(
              "mt-1 text-xs",
              saveState.kind === "error" ? "text-danger" : saveState.kind === "saved" ? "text-accent" : "text-muted",
            )}>{statusText}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="secondary" loading={downloading} disabled={documentEditing} onClick={() => void downloadPdf()}>
              <Download className="h-3.5 w-3.5" /> Download PDF
            </Button>
            <CopyButton text={canonicalText} label="Copy brief" />
            <Button size="sm" variant="ghost" onClick={() => { editorDraft.current = null; setDocumentEditing(!documentEditing); }}>
              <Pencil className="h-3.5 w-3.5" /> {documentEditing ? "Close editor" : "Edit document"}
            </Button>
          </div>
        </Card>

        {pendingBudget && <Alert tone="warn">
          The agreed budget is {pendingBudget.previous_value}. The proposed {pendingBudget.new_value} is awaiting review.
          <Link className="ml-2 underline underline-offset-2" href={`/projects/${project.id}?tab=clarification&view=history`}>
            Review budget change
          </Link>
        </Alert>}

        {brief.stale && !sections.suggested_document ? (
          <Alert tone="warn">
            {edited.length
              ? "Project evidence changed. Rebuild a suggested draft to review it alongside your edits."
              : "Confirmed project details changed. The saved brief stays visible until the update is ready."}
            <div className="mt-2 flex gap-1.5">
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  setSaving(true);
                  try {
                    onChange(await api.refreshBrief(project.id));
                  } catch (error) {
                    await reportSaveError(error, "Could not rebuild brief");
                  } finally { setSaving(false); }
                }}
                disabled={saving || rebuilding || Boolean(project.operation && ["queued", "running"].includes(project.operation.status))}
                loading={saving}
              >
                <RotateCcw className="h-3.5 w-3.5" /> {rebuilding ? "Generating draft…" : "Rebuild draft"}
              </Button>
            </div>
          </Alert>
        ) : null}

        {sections.suggested_document ? (
          <Alert tone="warn">
            A new draft is ready. Review it before choosing which version to keep.
            <div className="mt-2 flex flex-wrap gap-2">
              {sections.suggested_document.rich_document && <Button size="sm" variant="secondary"
                aria-expanded={previewSuggested} onClick={() => setPreviewSuggested(value => !value)}>
                {previewSuggested ? "Hide replacement preview" : "Preview replacement"}
              </Button>}
              {(["accept", "reject"] as const).map((decision) => (
                <Button key={decision} size="sm" onClick={async () => {
                  try {
                    await api.decideBriefSuggestion(project.id, decision);
                    await reloadOwner();
                    setPreviewSuggested(false);
                    setSaveState({ kind: "saved", text: decision === "accept" ? "Suggestion applied as a new revision." : "Suggestion rejected; your draft is preserved." });
                  } catch (error) {
                    await reportSaveError(error, "Could not update suggestion");
                  }
                }}>{decision === "accept" ? "Accept new draft" : "Keep previous draft"}</Button>
              ))}
            </div>
          </Alert>
        ) : null}
        {previewSuggested && sections.suggested_document?.rich_document && (
          <Card className="max-h-[70vh] overflow-y-auto p-4 sm:p-6">
            <SectionLabel>Generated replacement preview · not applied</SectionLabel>
            <div className="mt-3"><RichDocument document={sections.suggested_document.rich_document} /></div>
          </Card>
        )}

        <Card className="document-page overflow-hidden">
          <div ref={documentHeading} tabIndex={-1} className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
            <div className="flex items-center gap-2">
              <SectionLabel>{documentEditing ? "Editing brief" : "Saved brief"}</SectionLabel>
              {revisionLabel && isShared ? <Badge tone="info">{revisionLabel}</Badge> : null}
              {edited.length ? <Badge tone="info">{edited.length} edited</Badge> : null}
            </div>
            {!isShared ? <p className="text-xs text-muted">Private until you enable sharing.</p> : null}
          </div>

          {documentEditing ? (
            <div className="p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted">Edit the full brief. Saving while sharing is enabled creates a new immutable revision and requires fresh approvals.</p>
                <Button type="button" size="sm" variant="ghost" aria-expanded={documentSuggestOpen} onClick={() => setDocumentSuggestOpen((value) => !value)}>
                  <Sparkles className="h-3.5 w-3.5" aria-hidden /> {documentSuggestOpen ? "Hide suggestions" : "Suggest brief edits"}
                </Button>
              </div>
              {documentSuggestOpen && <EvidenceSuggestions projectId={project.id} surface="brief" onUse={applyBriefSuggestion} />}
              <BriefEditor
                key={`${appliedSuggestion.current || "saved-brief"}-${editorKey}`}
                initial={suggestedDocument ?? initialDocument}
                onSave={saveDocument}
                onChange={(doc, text) => { editorDraft.current = { doc, text }; }}
                onCancel={() => { editorDraft.current = null; setDocumentEditing(false); }}
                saving={saving}
              />
            </div>
          ) : canonicalDocument ? (
            <>
              <p className="px-6 pt-4 text-xs text-info">Saved document · identical to what authorized clients see.</p>
              <RichDocument document={canonicalDocument} />
            </>
          ) : (
            <>
              <ClientBriefPreview text={canonicalText} projectName={project.name} />
              <details className="border-t border-line px-5 py-4 sm:px-8">
                <summary className="cursor-pointer text-sm font-medium text-muted">Edit individual fields</summary>
                <div className="mt-4 space-y-4">
                  <EditableBlock
                    label="Project objective"
                    value={String(sections.overview ?? "")}
                    isEdited={edited.includes("overview")}
                    editing={editing === "overview"}
                    draft={draft}
                    saving={saving}
                    onDraft={setDraft}
                    onEdit={() => { setEditing("overview"); setDraft(String(sections.overview ?? "")); }}
                    onCancel={() => setEditing(null)}
                    onSave={() => void save("overview")}
                    suggest={<FieldSuggestions projectId={project.id} onUse={setDraft} />}
                  />
                  <div className="grid gap-3 sm:grid-cols-2">
                    {COPY_SECTIONS.map(({ key, label }) => (
                      <div key={String(key)} className="rounded-lg border border-line bg-bg/30 p-3">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-xs font-medium text-muted">{label}</p>
                          <CopyButton text={String(sections[key] ?? "To be confirmed")} label={`Copy ${label}`} />
                          <button
                            onClick={() => { setEditing(String(key)); setDraft(String(sections[key] ?? "")); }}
                            className="text-faint hover:text-ink"
                            aria-label={`Edit ${label}`}
                          >
                            <Pencil className="h-3 w-3" />
                          </button>
                        </div>
                        {editing === key ? (
                          <div className="mt-1.5 space-y-1.5">
                            <Textarea rows={2} value={draft} onChange={(e) => setDraft(e.target.value)} className="text-xs" />
                            <FieldSuggestions projectId={project.id} onUse={setDraft} />
                            <div className="flex gap-1.5">
                              <Button size="sm" variant="primary" loading={saving} onClick={() => void save(String(key))}>Save</Button>
                              <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                            </div>
                          </div>
                        ) : (
                          <p className={cn("mt-1 text-[13px] leading-snug", String(sections[key] ?? "").startsWith("To be confirmed") ? "text-warn" : "text-ink")}>
                            {String(sections[key] ?? "To be confirmed")}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                  <EditableBlock
                    label="Draft commercial terms"
                    value={String(sections.commercial_terms ?? "Add terms if needed")}
                    isEdited={edited.includes("commercial_terms")}
                    editing={editing === "commercial_terms"}
                    draft={draft}
                    saving={saving}
                    onDraft={setDraft}
                    onEdit={() => { setEditing("commercial_terms"); setDraft(String(sections.commercial_terms ?? "")); }}
                    onCancel={() => setEditing(null)}
                    onSave={() => void save("commercial_terms")}
                    suggest={<FieldSuggestions projectId={project.id} onUse={setDraft} />}
                  />
                </div>
              </details>
            </>
          )}
        </Card>
      </div>

      <aside className="studio-brief-sidebar space-y-3" aria-label="Brief settings and helper">
        <Card className="p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-ink">Share with clients</h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                {isShared
                  ? "Authorized clients automatically see the latest saved revision. New content requires fresh approvals."
                  : "Off. Only you can open and edit this brief."}
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={isShared}
              aria-label="Share brief with clients"
              disabled={sharing}
              onClick={() => void toggleSharing()}
              className={cn(
                "relative mt-0.5 inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors disabled:opacity-50",
                isShared ? "border-accent bg-accent" : "border-line-strong bg-raised",
              )}
            >
              <span className={cn("inline-block h-4 w-4 rounded-full bg-white shadow transition-transform", isShared ? "translate-x-6" : "translate-x-1")} />
            </button>
          </div>
          <p className="mt-2 text-xs text-muted" role="status">{isShared ? "Sharing on" : "Sharing off"}</p>
          {sharedResource.error ? <Alert tone="danger" className="mt-3">{sharedResource.error}</Alert> : null}
        </Card>

        <Card className="space-y-3 p-4">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-accent" />
            <h3 className="text-sm font-semibold text-ink">AI brief helper</h3>
          </div>
          <p className="text-xs leading-relaxed text-muted">
            Ask whether a brief detail matches the client request, replies, and project decisions. It will point out
            what is supported, contradicted, or still unconfirmed. It won&rsquo;t change your brief.
          </p>
          <div className="space-y-2" aria-live="polite">
            {helperTurns.map((turn, index) => (
              <article key={`${turn.role}-${index}`} className={turn.role === "user"
                ? "rounded-lg bg-bg/70 p-3 text-xs text-ink"
                : "rounded-lg border border-line bg-white p-3 text-xs text-ink"}>
                {turn.role === "assistant" && turn.assessment ? (
                  <Badge tone={turn.assessment === "supported" ? "accent"
                    : turn.assessment === "contradicted" ? "warn"
                      : turn.assessment === "partly_supported" ? "info" : "neutral"}>
                    {turn.assessment === "supported" ? "Supported by project info"
                      : turn.assessment === "partly_supported" ? "Partly supported"
                        : turn.assessment === "contradicted" ? "Conflicts with project info"
                          : "Not enough information"}
                  </Badge>
                ) : null}
                <p className="mt-1.5 whitespace-pre-wrap leading-relaxed">{turn.content}</p>
                {turn.evidence?.length ? (
                  <details className="mt-2 border-t border-line pt-2">
                    <summary className="cursor-pointer text-muted">Project records considered ({turn.evidence.length})</summary>
                    <ul className="mt-2 space-y-2">
                      {turn.evidence.map((item) => (
                        <li key={item.reference}>
                          <strong className="block font-medium">{item.label}</strong>
                          <span className="mt-0.5 block whitespace-pre-wrap text-muted">{item.content}</span>
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </article>
            ))}
          </div>
          {helperError ? <p role="alert" className="text-xs text-danger">{helperError}</p> : null}
          <Textarea
            value={helperQuestion}
            onChange={(event) => setHelperQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void askBriefHelper();
              }
            }}
            maxLength={1200}
            rows={3}
            disabled={helperBusy}
            placeholder="For example: Is the catalogue update approach confirmed?"
            aria-label="Ask the AI brief helper"
            className="text-xs"
          />
          <Button size="sm" variant="primary" loading={helperBusy} disabled={!helperQuestion.trim()} onClick={() => void askBriefHelper()}>
            <Send className="h-3.5 w-3.5" /> Ask about this brief
          </Button>
        </Card>
      </aside>
      </div>}
      </div>
      </div>

      {section === "approvals" && <section className="studio-brief-panel" aria-labelledby="studio-approvals-title">
        <Card className="studio-approval-card studio-brief-review-card">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-accent" />
              <h2 id="studio-approvals-title">Client Approvals</h2>
            </div>
            {shared ? <Badge tone={shared.fully_approved ? "accent" : "neutral"}>
              {shared.approved_count ?? 0}/{shared.required_count} approved
            </Badge> : null}
          </div>
          {sharedResource.error && <Alert tone="danger" className="mt-3">
            {sharedResource.error} <Button size="sm" onClick={() => void sharedResource.load()}>Retry</Button>
          </Alert>}
          {!sharedResource.data && !sharedResource.error ? <BrandLoader inline label="Loading client approvals…" className="mt-3" /> : null}
          {sharedResource.data && !shared ? (
            <p className="mt-2 text-xs leading-relaxed text-muted">
              {isShared ? "No shared revision has been created yet." : "Enable sharing to collect per-client approvals on the saved brief."}
            </p>
          ) : shared && (
            <>
              <p className="mt-2 text-sm text-muted">
                {shared.fully_approved
                  ? `All required clients approved revision ${shared.number ?? shared.revision.slice(0, 12)}.`
                  : `Approvals apply only to revision ${shared.number ?? shared.revision.slice(0, 12)}.`}
              </p>
              {summary.length ? (
                <>
                  <div className="studio-approval-filters">
                    <Input
                      type="search"
                      aria-label="Search client approvals"
                      placeholder="Find a client"
                      value={approvalSearch}
                      onChange={event => setApprovalSearch(event.target.value)}
                    />
                    <select
                      aria-label="Filter client approvals by status"
                      value={approvalFilter}
                      onChange={event => setApprovalFilter(event.target.value)}
                      className="h-9 w-full rounded-lg border border-line bg-panel px-3 text-[13px] text-ink"
                    >
                      <option value="all">All clients ({summary.length})</option>
                      <option value="awaiting">Awaiting ({summary.filter(row => row.status === "awaiting").length})</option>
                      <option value="approved">Approved ({shared.approved_count ?? 0})</option>
                      <option value="changes_requested">Changes requested ({shared.changes_requested_count ?? 0})</option>
                    </select>
                  </div>
                  <ul className="studio-approval-list" aria-label="Client approval summary">
                    {approvalRows.map((row) => (
                      <li key={row.id} className="studio-approval-row">
                        <div className="studio-approval-row-heading">
                          <p className="font-medium text-ink">{row.name}</p>
                          <Badge tone={approvalTone[row.status] ?? "neutral"}>{approvalLabel[row.status] ?? row.status}</Badge>
                        </div>
                        {row.acted_at ? <p className="mt-1 text-xs text-muted">{dateLabel(row.acted_at)}</p> : null}
                        {row.status === "changes_requested" && row.request_body ? (
                          <p className="mt-2 whitespace-pre-wrap rounded-md border border-line bg-white p-2 text-xs text-ink">
                            <span className="font-semibold">Correction request:</span> {row.request_body}
                          </p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                  {!approvalRows.length ? <p className="mt-2 text-xs text-muted">No clients match this search and status.</p> : null}
                </>
              ) : (
                <p className="mt-3 text-xs text-muted">No active clients have brief approval permission yet.</p>
              )}
              {shared.approvals?.length ? (
                <details className="mt-3 border-t border-line pt-2">
                  <summary className="cursor-pointer text-xs font-medium text-muted">
                    Approval records ({shared.approvals.length})
                  </summary>
                  <div className="mt-2 max-h-28 space-y-1 overflow-y-auto">
                    {shared.approvals.map((row) => (
                      <p key={`${row.id ?? row.name}-${row.date}`} className="text-xs text-muted">
                        {row.name} — Approved · {dateLabel(row.date)}
                      </p>
                    ))}
                  </div>
                </details>
              ) : null}
              {shared.unpublished_changes ? <Alert tone="warn" className="mt-3">A newer saved brief is syncing as the current revision.</Alert> : null}
            </>
          )}
        </Card>
      </section>}

      {section === "history" && <section className="studio-brief-panel" aria-labelledby="studio-history-title">
        <Card className="studio-brief-review-card">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-faint" />
            <h2 id="studio-history-title">Brief History</h2>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            Every saved revision is immutable. Clients see the newest shared revision as current and can open shared
            revisions in their Brief History. Load an older revision into the editor to publish it as a new revision;
            older approvals stay attached to their original revision.
          </p>
          {history.error && <Alert tone="danger" className="mt-3">
            {history.error} <Button size="sm" onClick={() => void (history.items.length ? history.loadMore() : history.load())}>Retry</Button>
          </Alert>}
          {revisionError ? <Alert tone="danger" className="mt-3">{revisionError}</Alert> : null}
          {revisionNotice ? <p role="status" className="mt-2 text-xs text-accent">{revisionNotice}</p> : null}
          {history.loading ? <BrandLoader inline label="Loading brief history…" className="mt-3" /> : null}
          {!history.loading && !history.error && !historyItems.length ? <p className="mt-3 text-sm text-muted">No revisions yet. Save a brief while sharing is enabled to create the first revision.</p> : null}
          {historyItems.length > 0 && (
            <>
              <p className="mt-2 text-xs text-muted">Showing {historyItems.length} of {history.total} revisions</p>
              <div className="studio-history-list">
                {historyItems.map((row) => {
                  const actionBusy = revisionBusy !== null;
                  const rowShareBusy = revisionBusy?.id === row.id && revisionBusy.action === "share";
                  const rowDeleteBusy = revisionBusy?.id === row.id && revisionBusy.action === "delete";
                  const label = row.number ?? row.revision.slice(0, 12);
                  return (
                    <details key={row.id} className="studio-history-row">
                      <summary className="studio-history-summary">
                        <span className="inline-flex flex-wrap items-center gap-1.5">
                          Revision {label}
                          {row.current ? <Badge tone="accent">Current</Badge>
                            : row.shared ? <Badge tone="info">Shared</Badge> : <Badge>Not shared</Badge>}
                          <span className="text-xs font-normal text-muted">{dateLabel(row.created_at)} · {row.approvals.length}/{row.required} approvals</span>
                        </span>
                      </summary>
                      <div className="mt-3 max-h-72 overflow-y-auto rounded-lg border border-line p-3">
                        {row.document ? <RichDocument document={row.document} /> : <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{row.body}</p>}
                      </div>
                      {row.approvals.length ? (
                        <div className="mt-2 max-h-24 space-y-1 overflow-y-auto">
                          {row.approvals.map((approval) => (
                            <p key={`${approval.id ?? approval.name}-${approval.date}`} className="text-xs text-muted">
                              {approval.name} — Approved · {dateLabel(approval.date)}
                            </p>
                          ))}
                        </div>
                      ) : <p className="mt-2 text-xs text-muted">No approvals recorded for this revision.</p>}
                      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
                        {!row.current && brief && <Button size="sm" variant="secondary" disabled={saving || actionBusy}
                          onClick={() => {
                            if (documentEditing && editorDraft.current) setRestorePending(row);
                            else loadSharedRevision(row);
                          }}>Use this revision</Button>}
                        <Button size="sm" variant="ghost" loading={downloading} onClick={() => void downloadPdf(row.document ? richDocumentText(row.document) : row.body)}>
                          <Download className="h-3 w-3" /> Download PDF
                        </Button>
                        <Button size="sm" variant={row.shared ? "outline" : "secondary"} loading={rowShareBusy}
                          disabled={saving || (actionBusy && !rowShareBusy)}
                          aria-label={`${row.shared ? "Hide" : "Share"} revision ${label} ${row.shared ? "from" : "with"} clients`}
                          onClick={() => void toggleRevisionSharing(row)}>
                          {row.shared ? <><EyeOff className="h-3 w-3" aria-hidden="true" /> Hide from clients</>
                            : <><Eye className="h-3 w-3" aria-hidden="true" /> Share with clients</>}
                        </Button>
                        <Button size="sm" variant="danger" loading={rowDeleteBusy}
                          disabled={saving || (actionBusy && !rowDeleteBusy)}
                          aria-label={`Delete revision ${label}`}
                          onClick={() => { setRevisionError(""); setRevisionNotice(""); setDeletePending(row); }}>
                          <Trash2 className="h-3 w-3" aria-hidden="true" /> Delete revision
                        </Button>
                      </div>
                    </details>
                  );
                })}
              </div>
              {history.hasMore ? (
                <Button className="mt-3 w-full" size="sm" variant="secondary" loading={history.loadingMore} onClick={() => void history.loadMore()}>
                  Load older revisions
                </Button>
              ) : null}
            </>
          )}
        </Card>
      </section>}

      <Dialog open={restorePending !== null} onOpenChange={open => { if (!open) setRestorePending(null); }}>
        <DialogContent title="Replace unsaved edits?" description="Load this older revision into the editor and discard the unsaved edits to the current draft.">
          <div className="studio-brief-actions">
            <Button variant="secondary" onClick={() => setRestorePending(null)}>Keep editing</Button>
            <Button variant="primary" onClick={() => { if (restorePending) loadSharedRevision(restorePending); }}>Load revision</Button>
          </div>
        </DialogContent>
      </Dialog>
      <Dialog open={deletePending !== null} onOpenChange={open => { if (!open && revisionBusy?.action !== "delete") setDeletePending(null); }}>
        <DialogContent title={`Delete revision ${deletePending ? deletePending.number ?? deletePending.revision.slice(0, 12) : ""}?`}
          description="This removes the revision from Brief History for you and authorized clients. The document content stays in your saved brief, and other revisions and approvals are unchanged.">
          {deletePending?.current ? <p className="mb-3 rounded-lg border border-warn/25 bg-warn/10 p-3 text-xs leading-relaxed text-warn">
            This is the currently shared revision. Clients will fall back to the newest remaining shared revision, or see no shared brief until another revision is saved or shared.
          </p> : null}
          <div className="studio-brief-actions">
            <Button variant="secondary" disabled={revisionBusy?.action === "delete"} onClick={() => setDeletePending(null)}>Cancel</Button>
            <Button variant="danger" loading={revisionBusy?.action === "delete"} disabled={!deletePending}
              onClick={() => { if (deletePending) void deleteRevision(deletePending); }}>Delete revision</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function FieldSuggestions({ projectId, onUse }: { projectId: string; onUse: (text: string) => void }) {
  const [open, setOpen] = React.useState(false);
  return (
    <div className="space-y-1.5">
      <Button type="button" size="sm" variant="ghost" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        <Sparkles className="h-3 w-3" aria-hidden /> {open ? "Hide suggestions" : "Suggest text"}
      </Button>
      {open && <EvidenceSuggestions projectId={projectId} surface="brief" onUse={(text) => onUse(text)} />}
    </div>
  );
}

function EditableBlock({
  label, value, isEdited, editing, draft, saving, onDraft, onEdit, onCancel, onSave, suggest,
}: {
  label: string; value: string; isEdited: boolean; editing: boolean; draft: string; saving: boolean;
  onDraft: (v: string) => void; onEdit: () => void; onCancel: () => void; onSave: () => void; suggest?: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-line bg-bg/30 p-3">
      <div className="flex items-center justify-between">
        <p className="text-[12px] uppercase tracking-[0.14em] text-faint">{label}</p>
        {isEdited ? <Badge tone="info">Edited</Badge> : null}
      </div>
      {editing ? (
        <div className="mt-1.5 space-y-1.5">
          <Textarea aria-label={`Edit ${label}`} rows={3} value={draft} onChange={(e) => onDraft(e.target.value)} className="text-xs" />
          {suggest}
          <div className="flex gap-1.5">
            <Button size="sm" variant="primary" loading={saving} onClick={onSave}>Save</Button>
            <Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
          </div>
        </div>
      ) : (
        <p className="mt-1 cursor-text text-[14px] leading-relaxed text-ink/90" onClick={onEdit} role="button" tabIndex={0}
          onKeyDown={(e) => e.key === "Enter" && onEdit()}>
          {value || "To be confirmed"}
        </p>
      )}
    </div>
  );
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

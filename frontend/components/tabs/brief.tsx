"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import {
  Check,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  FileText,
  GitCompareArrows,
  History,
  Pencil,
  Plus,
  RotateCcw,
  Trash2,
  Printer,
  Download,
  Eye,
  ShieldCheck,
} from "lucide-react";
import { RichDocument } from "@/components/rich-document";
import type { JSONContent } from "@tiptap/react";
import {
  CopyButton,
  SearchField,
  Evidence,
  Expandable,
} from "@/components/bits";
import { api } from "@/lib/api";
import type { BriefSections, Project } from "@/lib/types";
import { cn, dateLabel } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Input,
  SectionLabel,
  Textarea,
} from "@/components/ui/primitives";
import { Alert, EmptyState } from "@/components/bits";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";

const BriefEditor = dynamic(
  () => import("@/components/brief-editor").then((m) => m.BriefEditor),
  {
    ssr: false,
    loading: () => (
      <p className="p-6 text-sm text-muted">Opening document editor…</p>
    ),
  },
);

const COPY_SECTIONS: { key: keyof BriefSections; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "deadline", label: "Deadline" },
  { key: "budget", label: "Budget" },
  { key: "hosting", label: "Hosting" },
  { key: "content_ownership", label: "Content ownership" },
  { key: "acceptance_criteria", label: "Acceptance criteria" },
  { key: "definition_of_done", label: "Definition of done" },
];

export function BriefTab({
  project,
  onChange,
}: {
  project: Project;
  onChange: (p: Project) => void;
}) {
  const { push } = useToast();
  const [editing, setEditing] = React.useState<string | null>(null);
  const [draft, setDraft] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [downloading, setDownloading] = React.useState(false);
  const [approveOpen, setApproveOpen] = React.useState(false);
  const [note, setNote] = React.useState("");
  const [compare, setCompare] = React.useState<{
    versionId: string;
    diff: {
      added: string[];
      removed: string[];
      changed: { key: string; from: string; to: string }[];
    };
  } | null>(null);
  const [newDeliverable, setNewDeliverable] = React.useState("");

  const [documentEditing, setDocumentEditing] = React.useState(false);
  const [versionQuery, setVersionQuery] = React.useState("");
  const [versionOpen, setVersionOpen] = React.useState<Record<string, boolean>>(
    {},
  );
  const [deliverableQuery, setDeliverableQuery] = React.useState("");
  const [preview, setPreview] = React.useState<{
    title: string;
    sections: BriefSections;
  } | null>(null);
  const [editDeliverable, setEditDeliverable] = React.useState<string | null>(
    null,
  );
  const [deliverableText, setDeliverableText] = React.useState("");
  const brief = project.brief;
  const sections = brief?.sections ?? {};
  const edited = brief?.edited_fields ?? [];

  const downloadPdf = async (documentSections = sections) => {
    setDownloading(true);
    try {
      const { downloadBriefPdf } = await import("@/lib/brief-pdf");
      await downloadBriefPdf(serialise(project, documentSections), String(documentSections.title || project.name));
    } catch {
      push({ title: "Could not download PDF", description: "Please try again.", tone: "error" });
    } finally {
      setDownloading(false);
    }
  };

  const save = async (key: string) => {
    setSaving(true);
    try {
      await api.updateBrief(project.id, { [key]: draft }, [key]);
      onChange(await api.getProject(project.id));
      setEditing(null);
      push({
        title: "Section updated",
        description:
          "Manual edits are marked so they are never overwritten silently.",
        tone: "success",
      });
    } catch (e) {
      push({
        title: "Could not save",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  };

  const initialDocument: JSONContent = (sections.rich_document as
    JSONContent | undefined) ?? {
    type: "doc",
    content: serialise(project)
      .split("\n")
      .filter(Boolean)
      .map((line) => ({
        type: line.startsWith("#") ? "heading" : "paragraph",
        ...(line.startsWith("#") ? { attrs: { level: 2 } } : {}),
        content: [{ type: "text", text: line.replace(/^#+\s*/, "") }],
      })),
  };
  const saveDocument = async (doc: JSONContent, text: string) => {
    setSaving(true);
    try {
      await api.updateBrief(
        project.id,
        { rich_document: doc, rich_document_text: text },
        ["rich_document", "rich_document_text"],
      );
      onChange(await api.getProject(project.id));
      setDocumentEditing(false);
      push({ title: "Document draft saved", tone: "success" });
    } catch (e) {
      push({
        title: "Could not save document",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  };
  const copyAll = async () => {
    const text = String(sections.rich_document_text || serialise(project));
    const ok = await navigator.clipboard
      .writeText(text)
      .then(() => true)
      .catch(() => false);
    push(
      ok
        ? {
            title: "Brief copied",
            description: "Paste it into your proposal or email.",
            tone: "success",
          }
        : { title: "Clipboard blocked", tone: "error" },
    );
  };

  if (!brief) {
    return (
      <EmptyState
        icon={FileText}
        title="No brief yet"
        description="Analyse a client request first — the first draft is generated immediately, even with open questions."
      />
    );
  }

  return (
    <div className="workspace-columns grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className="min-w-0 space-y-3">
        {brief.stale ? (
          <Alert tone="warn">
            This project changed, but you have edited this
            brief by hand. It has not been overwritten. Rebuild it from the
            current facts, or keep your edits.
            <div className="mt-2 flex gap-1.5">
              <Button
                size="sm"
                variant="secondary"
                onClick={async () => {
                  await api.refreshBrief(project.id);
                  onChange(await api.getProject(project.id));
                  push({
                    title: "Brief rebuilt from current facts",
                    tone: "success",
                  });
                }}
              >
                Rebuild draft
              </Button>
            </div>
          </Alert>
        ) : null}

        <Card className="document-page overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
            <div className="flex items-center gap-2">
              <SectionLabel>Draft brief</SectionLabel>
              <Badge tone={brief.stale ? "warn" : "neutral"}>
                v{brief.version_no}
              </Badge>
              {edited.length ? (
                <Badge tone="info">{edited.length} edited</Badge>
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setDocumentEditing(!documentEditing)}
              >
                <Pencil className="h-3.5 w-3.5" />
                Edit document
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() =>
                  setPreview({ title: "Document preview", sections })
                }
              >
                <Eye className="h-3.5 w-3.5" />
                Preview
              </Button>
              <Button size="sm" variant="secondary" loading={downloading} disabled={documentEditing} title={documentEditing ? "Save your document before downloading" : undefined} onClick={() => downloadPdf()}>
                <Download className="h-3.5 w-3.5" /> Download PDF
              </Button>
              <Button size="sm" variant="ghost" onClick={copyAll}>
                <Copy className="h-3.5 w-3.5" /> Copy brief
              </Button>
              <Button
                size="sm"
                variant="primary"
                onClick={() => setApproveOpen(true)}
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; save
                version
              </Button>
            </div>
          </div>

          {documentEditing ? (
            <div className="p-4">
              <BriefEditor
                initial={initialDocument}
                onSave={saveDocument}
                onCancel={() => setDocumentEditing(false)}
                saving={saving}
              />
            </div>
          ) : sections.rich_document ? (
            <>
              <p className="px-6 pt-4 text-xs text-info">
                Manually edited document · client evidence is shown alongside.
              </p>
              <RichDocument document={sections.rich_document as JSONContent} />
            </>
          ) : (
            <div className="space-y-6 p-6 sm:p-8">
              <div>
                <h2 className="font-serif text-[20px] tracking-tight text-ink">
                  {sections.title ?? project.name}
                </h2>
                <p className="mt-1 text-[13px] text-faint">
                  Client: {sections.client || "To be confirmed"} · Status:{" "}
                  {project.status}
                </p>
              </div>

              <EditableBlock
                label="Overview"
                value={String(sections.overview ?? "")}
                isEdited={edited.includes("overview")}
                editing={editing === "overview"}
                draft={draft}
                saving={saving}
                onDraft={setDraft}
                onEdit={() => {
                  setEditing("overview");
                  setDraft(String(sections.overview ?? ""));
                }}
                onCancel={() => setEditing(null)}
                onSave={() => save("overview")}
              />

              <div className="grid gap-3 sm:grid-cols-2">
                {COPY_SECTIONS.filter((s) => s.key !== "overview").map(
                  ({ key, label }) => (
                    <div
                      key={String(key)}
                      className="rounded-lg border border-line bg-bg/30 p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-xs font-medium text-muted">
                          {label}
                        </p>
                        <CopyButton
                          text={String(sections[key] ?? "To be confirmed")}
                          label={`Copy ${label}`}
                        />
                        <button
                          onClick={() => {
                            setEditing(String(key));
                            setDraft(String(sections[key] ?? ""));
                          }}
                          className="text-faint hover:text-ink"
                          aria-label={`Edit ${label}`}
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                      </div>
                      {editing === key ? (
                        <div className="mt-1.5 space-y-1.5">
                          <Textarea
                            rows={2}
                            value={draft}
                            onChange={(e) => setDraft(e.target.value)}
                            className="text-xs"
                          />
                          <div className="flex gap-1.5">
                            <Button
                              size="sm"
                              variant="primary"
                              loading={saving}
                              onClick={() => save(String(key))}
                            >
                              Save
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => setEditing(null)}
                            >
                              Cancel
                            </Button>
                          </div>
                        </div>
                      ) : (
                        <p
                          className={cn(
                            "mt-1 text-[13px] leading-snug",
                            String(sections[key] ?? "").startsWith(
                              "To be confirmed",
                            )
                              ? "text-warn"
                              : "text-ink",
                          )}
                        >
                          {String(sections[key] ?? "To be confirmed")}
                        </p>
                      )}
                    </div>
                  ),
                )}
              </div>

              <BriefList
                label="Confirmed requirements"
                items={(sections.confirmed_requirements ?? []).map(
                  (r) => `${r.title}${r.value ? ` — ${r.value}` : ""}`,
                )}
              />
              <BriefList
                label="Features in scope"
                items={(sections.features ?? []).map((f) => f.title)}
              />

              {(sections.outstanding_decisions ?? []).length ? (
                <div>
                  <p className="mb-1.5 text-[12px] uppercase tracking-[0.14em] text-faint">
                    Outstanding decisions
                  </p>
                  <ul className="space-y-1">
                    {(sections.outstanding_decisions ?? []).map((d) => (
                      <li
                        key={d}
                        className="flex items-start gap-1.5 text-[13px] text-muted"
                      >
                        <span
                          className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-warn"
                          aria-hidden
                        />
                        {d}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {(sections.proposed_scope ?? []).length ? (
                <div>
                  <p className="mb-1.5 text-[12px] uppercase tracking-[0.14em] text-faint">
                    Proposed, not agreed
                  </p>
                  <ul className="space-y-1">
                    {(sections.proposed_scope ?? []).map((p) => (
                      <li
                        key={p.feature}
                        className="flex items-center gap-2 text-[13px] text-muted"
                      >
                        <Badge tone="info">{p.type}</Badge>
                        {p.feature}
                        {p.price_impact ? (
                          <span className="mono text-[12px] text-faint">
                            {p.price_impact}
                          </span>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {(sections.out_of_scope ?? []).length ? (
                <div>
                  <p className="mb-1.5 text-[12px] uppercase tracking-[0.14em] text-faint">
                    Explicitly out of scope
                  </p>
                  <div className="flex flex-wrap gap-1">
                    {(sections.out_of_scope ?? []).map((d) => (
                      <Badge key={d} tone="danger">
                        {d}
                      </Badge>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </Card>
        <Card className="p-5 sm:p-6">
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <p className="text-[12px] uppercase tracking-[0.14em] text-faint">
                Deliverables checklist
              </p>
              <span className="mono text-[12px] text-faint">
                {project.deliverables.filter((d) => d.done).length}/
                {project.deliverables.length} done
              </span>
            </div>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <SearchField
                value={deliverableQuery}
                onChange={setDeliverableQuery}
                placeholder="Search deliverables"
                className="flex-1"
              />
              <CopyButton
                text={project.deliverables
                  .map(
                    (d) => `${d.done ? "[x]" : "[ ]"} ${d.text} (${d.origin})`,
                  )
                  .join("\n")}
                label="Copy checklist"
              />
            </div>
            <div className="space-y-1">
              {project.deliverables
                .filter((d) =>
                  d.text.toLowerCase().includes(deliverableQuery.toLowerCase()),
                )
                .map((d) => (
                  <div
                    key={d.id}
                    className="group flex items-center gap-2 rounded-lg border border-line bg-bg/30 px-2.5 py-1.5"
                  >
                    <button
                      onClick={async () => {
                        await api.updateDeliverable(d.id, {
                          done: !d.done,
                        });
                        onChange(await api.getProject(project.id));
                      }}
                      className={cn(
                        "flex h-4 w-4 shrink-0 items-center justify-center rounded border transition-colors",
                        d.done
                          ? "border-accent/50 bg-accent/20 text-accent"
                          : "border-line-strong text-transparent hover:border-accent/40",
                      )}
                      aria-label={
                        d.done
                          ? `Mark ${d.text} as not done`
                          : `Mark ${d.text} as done`
                      }
                      aria-pressed={d.done}
                    >
                      <Check className="h-2.5 w-2.5" />
                    </button>
                    {editDeliverable === d.id ? (
                      <form
                        className="flex min-w-0 flex-1 gap-1"
                        onSubmit={async (e) => {
                          e.preventDefault();
                          if (!deliverableText.trim()) return;
                          try {
                            await api.updateDeliverable(d.id, {
                              text: deliverableText.trim(),
                            });
                            onChange(await api.getProject(project.id));
                            setEditDeliverable(null);
                          } catch {
                            push({
                              title: "Could not save deliverable",
                              tone: "error",
                            });
                          }
                        }}
                      >
                        <Input
                          aria-label="Deliverable text"
                          value={deliverableText}
                          onChange={(e) => setDeliverableText(e.target.value)}
                        />
                        <Button type="submit" size="sm">
                          Save
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => setEditDeliverable(null)}
                        >
                          Cancel
                        </Button>
                      </form>
                    ) : (
                      <button
                        className={cn(
                          "min-w-0 flex-1 text-left text-sm",
                          d.done ? "text-faint line-through" : "text-ink",
                        )}
                        onClick={() => {
                          setEditDeliverable(d.id);
                          setDeliverableText(d.text);
                        }}
                        title="Edit deliverable"
                      >
                        {d.text}
                      </button>
                    )}
                    <Badge tone={d.origin === "confirmed" ? "accent" : "info"}>
                      {d.origin === "confirmed"
                        ? "Client-confirmed"
                        : "Proposed"}
                    </Badge>
                    <button
                      onClick={async () => {
                        await api.deleteDeliverable(d.id);
                        onChange(await api.getProject(project.id));
                      }}
                      className="text-faint transition-opacity hover:text-danger"
                      aria-label={`Remove ${d.text}`}
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              <div className="flex items-center gap-1.5 pt-1">
                <Input
                  value={newDeliverable}
                  onChange={(e) => setNewDeliverable(e.target.value)}
                  placeholder="Add a proposed deliverable…"
                  className="h-8 text-xs"
                  onKeyDown={async (e) => {
                    if (e.key === "Enter" && newDeliverable.trim()) {
                      await api.addDeliverable(
                        project.id,
                        newDeliverable.trim(),
                      );
                      setNewDeliverable("");
                      onChange(await api.getProject(project.id));
                    }
                  }}
                />
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={!newDeliverable.trim()}
                  onClick={async () => {
                    await api.addDeliverable(project.id, newDeliverable.trim());
                    setNewDeliverable("");
                    onChange(await api.getProject(project.id));
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                </Button>
              </div>
              <p className="pt-1 text-[12px] leading-relaxed text-faint">
                Ticking a deliverable records delivery status only. It never
                changes the agreed scope.
              </p>
            </div>
          </div>
        </Card>
        {sections.rich_document && !documentEditing ? (
          <Button variant="outline" onClick={() => setDocumentEditing(true)}>
            Continue editing document
          </Button>
        ) : null}
      </div>

      {/* ------------------------------------------------------------- versions */}
      <aside className="space-y-3">
        <Card className="bg-[#edf3ef] p-5">
          <div className="mb-3 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-accent" />
            <h3 className="text-sm font-semibold">Source evidence</h3>
          </div>
          <div className="max-h-72 space-y-4 overflow-y-auto">
            {project.requirements
              .filter(
                (r) => r.status === "active" && r.category === "confirmed",
              )
              .map((r) => (
                <div key={r.id}>
                  <p className="mb-1 text-xs font-medium">{r.title}</p>
                  {r.quote ? (
                    <Evidence quote={r.quote} />
                  ) : (
                    <Badge tone="info">Manual information</Badge>
                  )}
                </div>
              ))}
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-2">
            <History className="h-3.5 w-3.5 text-faint" />
            <p className="text-[13px] font-medium text-ink">Version history</p>
          </div>
          <p className="mt-1 text-[12px] leading-relaxed text-faint">
            Approved versions are immutable. Later client messages never rewrite
            them.
          </p>
          <SearchField
            value={versionQuery}
            onChange={setVersionQuery}
            placeholder="Search brief versions"
            className="mt-3"
          />
          <div className="mt-3 space-y-1.5">
            {project.versions.length === 0 ? (
              <p className="text-[12px] text-faint">No versions yet.</p>
            ) : (
              project.versions
                .filter((v) =>
                  `${v.version_no} ${v.approval_note} ${JSON.stringify(v.sections)}`
                    .toLowerCase()
                    .includes(versionQuery.toLowerCase()),
                )
                .map((v) => (
                  <Expandable
                    key={v.id}
                    open={!!versionOpen[v.id]}
                    onToggle={() =>
                      setVersionOpen((o) => ({ ...o, [v.id]: !o[v.id] }))
                    }
                    summary={
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="mono text-[12px] text-ink">
                          v{v.version_no}
                        </span>
                        <Badge
                          tone={v.status === "approved" ? "accent" : "neutral"}
                        >
                          {v.status}
                        </Badge>
                        <span className="ml-auto text-[12px] text-faint">
                          {v.status === "approved"
                            ? dateLabel(v.approved_at)
                            : dateLabel(v.updated_at)}
                        </span>
                      </div>
                    }
                    className={
                      v.status === "approved"
                        ? "border-accent/20 bg-[#f1f7f3]"
                        : "bg-white"
                    }
                  >
                    {v.approval_note ? (
                      <p className="mt-1 text-[12px] italic text-muted">
                        &ldquo;{v.approval_note}&rdquo;
                      </p>
                    ) : null}
                    <div className="mt-1.5 flex flex-wrap items-center gap-1">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          setPreview({
                            title: `Version ${v.version_no}`,
                            sections: v.sections,
                          })
                        }
                      >
                        <Eye className="h-3 w-3" />
                        Preview
                      </Button>
                      <Button size="sm" variant="ghost" loading={downloading} onClick={() => downloadPdf(v.sections)}>
                        <Download className="h-3 w-3" /> Download PDF
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          const res = await api.compareVersions(
                            project.id,
                            v.id,
                          );
                          setCompare({ versionId: v.id, diff: res.diff });
                        }}
                      >
                        <GitCompareArrows className="h-3 w-3" /> Compare
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          await api.restoreVersion(project.id, v.id);
                          onChange(await api.getProject(project.id));
                          push({
                            title: `Restored v${v.version_no} as the working draft`,
                            tone: "success",
                          });
                        }}
                      >
                        <RotateCcw className="h-3 w-3" /> Restore
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          const ok = await navigator.clipboard
                            .writeText(serialise(project, v.sections))
                            .then(() => true)
                            .catch(() => false);
                          push(
                            ok
                              ? {
                                  title: `v${v.version_no} copied`,
                                  tone: "success",
                                }
                              : { title: "Clipboard blocked", tone: "error" },
                          );
                        }}
                      >
                        <Copy className="h-3 w-3" />
                      </Button>
                    </div>
                  </Expandable>
                ))
            )}
          </div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center gap-2">
            <ClipboardCheck className="h-3.5 w-3.5 text-faint" />
            <p className="text-[13px] font-medium text-ink">
              What approval means
            </p>
          </div>
          <p className="mt-2 text-[12px] leading-relaxed text-muted">
            Recording approval stores a snapshot of what you and the client
            agreed, with your note as the reference. BriefReady does not contact
            the client and does not verify the approval itself.
          </p>
        </Card>
      </aside>

      <Dialog open={!!preview} onOpenChange={(v) => !v && setPreview(null)}>
        <DialogContent
          title={preview?.title ?? "Preview"}
          description="Review the document as it will be shared."
          className="brief-print-preview !w-[min(840px,calc(100vw-2rem))]"
        >
          <Button
            variant="outline"
            onClick={() => window.print()}
            className="mb-4"
          >
            <Printer className="h-4 w-4" />
            Print / Save as PDF
          </Button>
          {preview?.sections.rich_document ? (
            <RichDocument
              document={preview.sections.rich_document as JSONContent}
            />
          ) : (
            <pre className="whitespace-pre-wrap rounded-xl bg-white p-4 font-sans text-sm leading-relaxed">
              {preview ? serialise(project, preview.sections) : ""}
            </pre>
          )}
        </DialogContent>
      </Dialog>
      <Dialog open={approveOpen} onOpenChange={setApproveOpen}>
        <DialogContent
          title="Record client approval"
          description="This freezes the current brief as an immutable version. Keep working on a new draft afterwards."
        >
          <div className="space-y-3">
            {project.questions.filter((q) => q.status === "open").length ? (
              <Alert tone="warn">
                {project.questions.filter((q) => q.status === "open").length}{" "}
                questions are still unanswered. Fields without an answer stay
                marked “To be confirmed”.
              </Alert>
            ) : null}
            <Input
              autoFocus
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Reference, e.g. “Approved by email, 12 Dec”"
              maxLength={500}
            />
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setApproveOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                onClick={async () => {
                  try {
                    const res = await api.approveBrief(project.id, note);
                    onChange(res.project);
                    setApproveOpen(false);
                    setNote("");
                    push({ title: "Approved version saved", tone: "success" });
                  } catch (e) {
                    push({
                      title: "Could not save approval",
                      description: e instanceof Error ? e.message : "",
                      tone: "error",
                    });
                  }
                }}
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Save approved version
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={!!compare} onOpenChange={(o) => !o && setCompare(null)}>
        <DialogContent
          title="Compare with current draft"
          description="Changes from the current draft to the selected saved version."
          className="!w-[min(850px,calc(100vw-2rem))]"
        >
          {compare ? (
            <div className="max-h-[60vh] space-y-3 overflow-y-auto">
              {!compare.diff.added.length &&
                !compare.diff.removed.length &&
                !compare.diff.changed.length && (
                  <p className="text-sm text-muted">
                    This version matches the current draft.
                  </p>
                )}
              <DiffGroup
                label="Added"
                tone="accent"
                items={compare.diff.added}
              />
              <DiffGroup
                label="Removed"
                tone="danger"
                items={compare.diff.removed}
              />
              {compare.diff.changed.length ? (
                <div>
                  <p className="mb-1 text-[12px] uppercase tracking-wider text-faint">
                    Changed
                  </p>
                  <ul className="space-y-1">
                    {compare.diff.changed.map((c) => (
                      <li
                        key={c.key}
                        className="rounded-md border border-line bg-bg/40 px-2 py-1.5 text-[12px]"
                      >
                        <p className="text-ink">{c.key}</p>
                        <div className="mt-2 grid gap-3 sm:grid-cols-2">
                          <div className="rounded-lg bg-[#fbecf0] p-3">
                            <p className="mb-1 text-xs text-muted">
                              Current draft
                            </p>
                            <p>{c.from || "—"}</p>
                          </div>
                          <div className="rounded-lg bg-[#e7f1eb] p-3">
                            <p className="mb-1 text-xs text-muted">
                              Saved version
                            </p>
                            <p>{c.to || "—"}</p>
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function DiffGroup({
  label,
  items,
  tone,
}: {
  label: string;
  items: string[];
  tone: "accent" | "danger";
}) {
  if (!items.length) return null;
  return (
    <div>
      <p className="mb-1 text-[12px] uppercase tracking-wider text-faint">
        {label}
      </p>
      <div className="flex flex-wrap gap-1">
        {items.map((i) => (
          <Badge key={i} tone={tone}>
            {i}
          </Badge>
        ))}
      </div>
    </div>
  );
}

function BriefList({ label, items }: { label: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <p className="mb-1.5 text-[12px] uppercase tracking-[0.14em] text-faint">
        {label}
      </p>
      <ul className="grid gap-1 sm:grid-cols-2">
        {items.map((i) => (
          <li
            key={i}
            className="flex items-start gap-1.5 text-[13px] text-ink/90"
          >
            <Check
              className="mt-0.5 h-3 w-3 shrink-0 text-accent/70"
              aria-hidden
            />
            {i}
          </li>
        ))}
      </ul>
    </div>
  );
}

function EditableBlock({
  label,
  value,
  isEdited,
  editing,
  draft,
  saving,
  onDraft,
  onEdit,
  onCancel,
  onSave,
}: {
  label: string;
  value: string;
  isEdited: boolean;
  editing: boolean;
  draft: string;
  saving: boolean;
  onDraft: (v: string) => void;
  onEdit: () => void;
  onCancel: () => void;
  onSave: () => void;
}) {
  return (
    <div className="rounded-lg border border-line bg-bg/30 p-3">
      <div className="flex items-center justify-between">
        <p className="text-[12px] uppercase tracking-[0.14em] text-faint">
          {label}
        </p>
        {isEdited ? <Badge tone="info">Edited</Badge> : null}
      </div>
      {editing ? (
        <div className="mt-1.5 space-y-1.5">
          <Textarea
            aria-label={`Edit ${label}`}
            rows={3}
            value={draft}
            onChange={(e) => onDraft(e.target.value)}
            className="text-xs"
          />
          <div className="flex gap-1.5">
            <Button
              size="sm"
              variant="primary"
              loading={saving}
              onClick={onSave}
            >
              Save
            </Button>
            <Button size="sm" variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <p
          className="mt-1 cursor-text text-[14px] leading-relaxed text-ink/90"
          onClick={onEdit}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => e.key === "Enter" && onEdit()}
        >
          {value || "To be confirmed"}
        </p>
      )}
    </div>
  );
}

function serialise(project: Project, sectionsOverride?: BriefSections): string {
  const s = sectionsOverride ?? project.brief?.sections ?? {};
  if (s.rich_document_text) return String(s.rich_document_text);
  const lines: string[] = [];
  lines.push(`# ${s.title ?? project.name}`);
  lines.push("");
  lines.push(`Client: ${s.client || "To be confirmed"}`);
  lines.push(`Deadline: ${s.deadline || "To be confirmed"}`);
  lines.push(`Budget: ${s.budget || "To be confirmed"}`);
  lines.push("");
  if (s.overview) lines.push(String(s.overview), "");
  if ((s.confirmed_requirements ?? []).length) {
    lines.push("## Confirmed requirements");
    (s.confirmed_requirements ?? []).forEach((r) =>
      lines.push(`- ${r.title}${r.value ? `: ${r.value}` : ""}`),
    );
    lines.push("");
  }
  if ((s.features ?? []).length) {
    lines.push("## Features");
    (s.features ?? []).forEach((f) => lines.push(`- ${f.title}`));
    lines.push("");
  }
  if ((s.deliverables ?? []).length) {
    lines.push("## Deliverables");
    (s.deliverables ?? []).forEach((d) =>
      lines.push(`- ${d.text} (${d.origin})`),
    );
    lines.push("");
  }
  for (const key of [
    "objectives",
    "constraints",
    "technical_requirements",
  ] as const) {
    const items = s[key];
    if (Array.isArray(items) && items.length) {
      lines.push(`## ${key.replace(/_/g, " ")}`);
      items.forEach((item: string | { title: string; value: string }) =>
        lines.push(
          typeof item === "string"
            ? `- ${item}`
            : `- ${item.title}: ${item.value}`,
        ),
      );
    }
  }
  if ((s.proposed_scope ?? []).length) {
    lines.push("## Proposed scope awaiting decisions");
    (s.proposed_scope ?? []).forEach((p) =>
      lines.push(`- ${p.feature} (${p.type}) ${p.price_impact}`),
    );
  }
  lines.push("## Responsibilities");
  lines.push(
    `- Hosting: ${(s.responsibilities ?? []).find((r) => r.title.toLowerCase().includes("hosting"))?.value ?? "To be confirmed"}`,
  );
  lines.push(`- Content: ${s.content_ownership || "To be confirmed"}`);
  lines.push(
    `- Acceptance criteria: ${s.acceptance_criteria || "To be confirmed"}`,
  );
  lines.push(
    `- Definition of done: ${s.definition_of_done || "To be confirmed"}`,
  );
  lines.push("");
  if ((s.outstanding_decisions ?? []).length) {
    lines.push("## Outstanding decisions");
    (s.outstanding_decisions ?? []).forEach((d) => lines.push(`- ${d}`));
    lines.push("");
  }
  if ((s.out_of_scope ?? []).length) {
    lines.push("## Out of scope");
    (s.out_of_scope ?? []).forEach((d) => lines.push(`- ${d}`));
    lines.push("");
  }
  return lines.join("\n");
}

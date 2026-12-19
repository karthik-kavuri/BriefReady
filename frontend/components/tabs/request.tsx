"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ChevronsDownUp,
  ChevronsUpDown,
  FileEdit,
  ListChecks,
  Pencil,
  RotateCw,
  Trash2,
  X,
} from "lucide-react";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { api } from "@/lib/api";
import type { Category, Project, Requirement } from "@/lib/types";
import { cn } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Input,
  SectionLabel,
  Textarea,
} from "@/components/ui/primitives";
import {
  Alert,
  CategoryBadge,
  CopyButton,
  Evidence,
  Expandable,
  SearchField,
  categoryMeta,
} from "@/components/bits";
import { PasteBox } from "@/components/paste-box";
import { useToast } from "@/components/ui/toast";

const ORDER: Category[] = ["confirmed", "unclear", "missing", "excluded"];

const SECTION_COPY: Record<Category, string> = {
  confirmed: "Supported by the client’s words.",
  unclear: "Needs a more specific answer.",
  missing: "A decision the client has yet to address.",
  excluded: "Explicitly outside the agreed scope.",
};

export function RequestTab({
  project,
  onChange,
}: {
  project: Project;
  onChange: (p: Project) => void;
}) {
  const { push } = useToast();
  const [clearOpen, setClearOpen] = React.useState(false);
  const [editing, setEditing] = React.useState(false);
  const [draft, setDraft] = React.useState(project.request.text);
  const [sending, setBusy] = React.useState(false);
  const analysing = ["analyze_request", "reanalyze"].includes(project.operation?.kind ?? "") &&
    ["queued", "running"].includes(project.operation?.status ?? "");
  const busy = sending || analysing;
  const [revisionBeingAnalysed, setRevisionBeingAnalysed] = React.useState<number | null>(null);
  React.useEffect(() => {
    if (revisionBeingAnalysed !== null && project.request.seq > revisionBeingAnalysed) {
      setEditing(false);
      setRevisionBeingAnalysed(null);
    }
  }, [project.request.seq, revisionBeingAnalysed]);
  const [error, setError] = React.useState<string | null>(null);
  const [query, setQuery] = React.useState("");
  const [categoryFilter, setCategoryFilter] = React.useState<string>("all");
  const [open, setOpen] = React.useState<Record<string, boolean>>({});

  const [selected, setSelected] = React.useState<Requirement | null>(null);
  const evidenceId = useSearchParams().get("requirement");
  React.useEffect(() => {
    if (evidenceId) setSelected(project.requirements.find(row => row.id === evidenceId) ?? null);
  }, [evidenceId, project.requirements]);

  const [sourceWidth, setSourceWidth] = React.useState(39);
  const splitRef = React.useRef<HTMLDivElement>(null);
  const evidenceSource = selected?.source_id
    ? project.sources?.find((s) => s.id === selected.source_id)
    : null;
  const sourceText = evidenceSource?.text ?? project.request.text;
  const quoteStart = selected?.quote ? sourceText.indexOf(selected.quote) : -1;
  const hasRequest = project.request.text.length > 0;

  const grouped = React.useMemo(() => {
    const q = query.trim().toLowerCase();
    return ORDER.filter(
      (category) => categoryFilter === "all" || categoryFilter === category,
    ).map((category) => ({
      category,
      items: project.requirements.filter((r) => {
        if (r.category !== category) return false;
        if (r.status === "superseded") return false;
        if (!q) return true;
        return [r.title, r.value, r.quote, r.explanation, r.field]
          .join(" ")
          .toLowerCase()
          .includes(q);
      }),
    }));
  }, [project.requirements, query, categoryFilter]);

  const analyse = async (text: string) => {
    setBusy(true);
    setError(null);
    try {
      const p = await api.analyzeRequest(project.id, text, true);
      setRevisionBeingAnalysed(project.request.seq);
      onChange(p);
    } catch (e) {
      const message = e instanceof Error ? e.message : "";
      setError(message || "This request could not be analysed.");
      push({
        title: "Request not analysed",
        description: message,
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  };

  const reanalyze = async () => {
    setBusy(true);
    setError(null);
    try {
      const p = await api.reanalyze(project.id, true);
      onChange(p);
    } catch (e) {
      const message = e instanceof Error ? e.message : "";
      setError(message || "This request could not be re-analysed.");
      push({
        title: "Request not re-analysed",
        description: message,
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  };

  if (!hasRequest && !editing) {
    return (
      <div className="mx-auto max-w-2xl">
        <RequestHistory project={project} busy={busy} onUse={(text) => void analyse(text)} />
        <PasteBox
          onSubmit={analyse}
          loading={busy}
          error={error}
          submitLabel="Analyse request"
          placeholder="Paste the client's message as received. Vague or missing details will be flagged automatically."
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Dialog open={clearOpen} onOpenChange={setClearOpen}>
        <DialogContent
          title="Clear the original request?"
          description="The current request will be cleared. Historical evidence and recorded client replies remain available."
        >
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setClearOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  onChange(await api.clearRequest(project.id));
                  setSelected(null);
                  setClearOpen(false);
                  push({ title: "Request cleared", tone: "success" });
                } catch (e) {
                  push({
                    title: "Could not clear request",
                    description: e instanceof Error ? e.message : "",
                    tone: "error",
                  });
                } finally {
                  setBusy(false);
                }
              }}
            >
              Clear request
            </Button>
          </div>
        </DialogContent>
      </Dialog>
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#dce3f6] bg-[#edf1fc] p-3">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-[#4c649f]">
            Your draft is ready
          </p>
          <p className="mt-0.5 text-xs text-muted">
            Review the evidence, then refine or copy your project brief.
          </p>
        </div>
        <Link href={`/projects/${project.id}?tab=brief`}>
          <Button variant="primary" size="sm">
            Open editable brief
          </Button>
        </Link>
        <Link href={`/projects/${project.id}?tab=clarification&view=questions`}>
          <Button variant="outline" size="sm">Open questions</Button>
        </Link>
      </div>
      {error ? (
        <Alert tone="danger" className="text-sm">
          {error}
        </Alert>
      ) : null}
      <RequestHistory project={project} busy={busy} onUse={(text) => void analyse(text)} />
      <div
        ref={splitRef}
        className="request-split"
        style={{ "--source-width": `${sourceWidth}%` } as React.CSSProperties}
      >
        <div className="source-panel space-y-3">
          <div className="flex items-center justify-between">
            <SectionLabel>
              {evidenceSource?.kind === "response"
                ? `Client response #${evidenceSource.seq}`
                : "Original client request"}
            </SectionLabel>
            <div className="flex items-center gap-1">
              <CopyButton text={project.request.text} label="Copy" />
              <Button
                variant="ghost"
                size="icon"
                aria-label="Clear original request"
                onClick={() => setClearOpen(true)}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setDraft(project.request.text);
                  setError(null);
                  setEditing((e) => !e);
                }}
              >
                {editing ? (
                  <X className="h-3.5 w-3.5" />
                ) : (
                  <FileEdit className="h-3.5 w-3.5" />
                )}
                {editing ? "Cancel" : "Edit"}
              </Button>
            </div>
          </div>

          {editing ? (
            <Card className="p-3">
              <Textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={9}
                className="bg-bg/60 text-[14px]"
                aria-label="Edit the client request"
              />
              <p className="mt-2 text-[12px] leading-relaxed text-faint">
                Editing keeps a record of the original request.
                Requirements are rebuilt from the new text; answers already
                received from the client are preserved.
              </p>
              <div className="mt-2 flex items-center gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  loading={busy}
                  onClick={() => analyse(draft)}
                >
                  <RotateCw className="h-3.5 w-3.5" /> Save and re-analyse
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setEditing(false)}
                >
                  Cancel
                </Button>
                <span className="mono ml-auto text-[12px] text-faint">
                  {draft.trim().length} chars
                </span>
              </div>
            </Card>
          ) : (
            <Card className="p-4">
              <p className="whitespace-pre-wrap text-[14px] leading-[1.75] text-ink/90">
                {quoteStart >= 0 && selected ? (
                  <>
                    {sourceText.slice(0, quoteStart)}
                    <mark key={selected.id} className="evidence-mark">
                      {selected.quote}
                    </mark>
                    {sourceText.slice(quoteStart + selected.quote.length)}
                  </>
                ) : (
                  sourceText
                )}
              </p>
              {selected && (
                <p className="mt-3 rounded-lg bg-[#edf0fc] p-2.5 text-xs text-info">
                  Evidence for {selected.title}
                  {quoteStart < 0
                    ? " · Exact source unavailable in this snapshot"
                    : ""}
                  <button
                    className="ml-2 underline"
                    onClick={() => setSelected(null)}
                  >
                    Clear selection
                  </button>
                </p>
              )}
              <div className="mt-4 flex items-center justify-between border-t border-line/70 pt-2.5">
                <span className="mono text-[12px] text-faint">
                  {project.request.text.length} chars
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={reanalyze}
                  loading={busy}
                >
                  <RotateCw className="h-3.5 w-3.5" /> Re-analyse
                </Button>
              </div>
            </Card>
          )}

          <Card className="p-3">
            <div className="flex items-center gap-2">
              <ListChecks className="h-3.5 w-3.5 text-faint" />
              <p className="text-[12px] font-medium text-ink">
                Analysis summary
              </p>
            </div>
            <p className="mt-1.5 text-[12px] leading-relaxed text-muted">
              Confirmed items are backed by an exact quote. Vague or conditional
              wording is marked Unclear, and unaddressed details are listed as
              Missing.
            </p>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {ORDER.map((c) => {
                const n = project.requirements.filter(
                  (r) => r.category === c && r.status !== "superseded",
                ).length;
                if (c === "excluded" && n === 0) return null;
                return <CategoryBadge key={c} category={c} count={n} />;
              })}
            </div>
            {project.review_warning ? (
              <Alert tone="warn" className="mt-3">
                This review may have missed some details. Check the findings or try again.
              </Alert>
            ) : null}
          </Card>
        </div>

        <div
          role="separator"
          aria-label="Resize request panel"
          aria-orientation="vertical"
          aria-valuenow={sourceWidth}
          aria-valuemin={25}
          aria-valuemax={60}
          tabIndex={0}
          className="split-handle"
          onKeyDown={(e) => {
            if (e.key === "ArrowLeft") {
              e.preventDefault();
              setSourceWidth((v) => Math.max(25, v - 2));
            }
            if (e.key === "ArrowRight") {
              e.preventDefault();
              setSourceWidth((v) => Math.min(60, v + 2));
            }
          }}
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => {
            if (
              !e.currentTarget.hasPointerCapture(e.pointerId) ||
              !splitRef.current
            )
              return;
            const bounds = splitRef.current.getBoundingClientRect();
            setSourceWidth(
              Math.max(
                25,
                Math.min(60, ((e.clientX - bounds.left) / bounds.width) * 100),
              ),
            );
          }}
          onPointerUp={(e) =>
            e.currentTarget.releasePointerCapture(e.pointerId)
          }
        />
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter requirement status"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
            >
              <option value="all">All findings</option>
              {ORDER.map((c) => (
                <option key={c} value={c}>
                  {categoryMeta(c).label}
                </option>
              ))}
            </select>
            <SearchField
              value={query}
              onChange={setQuery}
              placeholder="Search findings, quotes, fields"
              className="min-w-[180px] flex-1"
            />
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                const next: Record<string, boolean> = {};
                grouped.forEach(({ items }) => {
                  items.forEach((r) => {
                    next[r.id] = true;
                  });
                });
                setOpen(next);
              }}
            >
              <ChevronsUpDown className="h-3.5 w-3.5" /> Expand all
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setOpen({})}>
              <ChevronsDownUp className="h-3.5 w-3.5" /> Collapse
            </Button>
          </div>

          {project.requirements.length === 0 ? (
            <Alert tone="warn">
              This request produced no findings. Try pasting a longer, more
              concrete message.
            </Alert>
          ) : null}

          {grouped.map(({ category, items }) => {
            if (items.length === 0 && category === "excluded") return null;
            const meta = categoryMeta(category);
            const Icon = meta.icon;
            return (
              <section key={category} aria-labelledby={`sec-${category}`}>
                <div className="mb-1.5 flex items-center gap-2">
                  <Icon
                    className={cn(
                      "h-3.5 w-3.5",
                      category === "confirmed" && "text-accent",
                      category === "unclear" && "text-warn",
                      category === "missing" && "text-danger",
                      category === "excluded" && "text-danger",
                    )}
                  />
                  <h3
                    id={`sec-${category}`}
                    className="text-[13px] font-medium text-ink"
                  >
                    {meta.label}
                  </h3>
                  <span className="mono text-[12px] text-faint">
                    {items.length}
                  </span>
                  <span className="hidden truncate text-xs text-faint xl:block">
                    — {SECTION_COPY[category]}
                  </span>
                </div>

                {items.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-line px-3 py-3 text-[12px] text-faint">
                    Nothing here.
                  </div>
                ) : (
                  <div
                    className={`requirement-stack requirement-${category} space-y-2`}
                  >
                    {items.map((r) => (
                      <RequirementCard
                        key={r.id}
                        req={r}
                        open={!!open[r.id]}
                        onToggle={() => {
                          setOpen((o) => ({ ...o, [r.id]: !o[r.id] }));
                          setSelected(r);
                        }}
                        onSaved={onChange}
                        projectId={project.id}
                      />
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function RequestHistory({
  project,
  busy,
  onUse,
}: {
  project: Project;
  busy: boolean;
  onUse: (text: string) => void;
}) {
  if (project.request.versions <= 1) return null;
  return (
    <details className="mb-4 rounded-xl border border-line bg-white p-4 text-sm">
        <summary className="cursor-pointer font-medium">Request history</summary>
        <p className="mt-2 text-xs text-muted">Using an earlier request analyses it as a new revision; existing work remains in its own history.</p>
        <div className="mt-3 space-y-3">{project.sources.filter((source) => source.kind === "request").map((source) =>
          <details key={source.id} className="rounded-lg border border-line p-3">
            <summary className="cursor-pointer">{source.seq === 1 ? "Original client message" : `Revision ${source.seq - 1}`}</summary>
            <p className="mt-2 whitespace-pre-wrap break-words text-muted">{source.text || "Request cleared."}</p>
            {source.seq !== project.request.seq && source.text.trim() ? (
              <Button className="mt-3" size="sm" variant="secondary" disabled={busy}
                onClick={() => onUse(source.text)}>Use this request</Button>
            ) : source.seq === project.request.seq ? (
              <p className="mt-2 text-xs font-medium text-accent">Current request</p>
            ) : null}
          </details>)}</div>
    </details>
  );
}

function RequirementCard({
  req,
  open,
  onToggle,
  onSaved,
  projectId,
}: {
  req: Requirement;
  open: boolean;
  onToggle: () => void;
  onSaved: (p: Project) => void;
  projectId: string;
}) {
  const { push } = useToast();
  const [editing, setEditing] = React.useState(false);
  const [value, setValue] = React.useState(req.value);
  const [title, setTitle] = React.useState(req.title);
  const [saving, setSaving] = React.useState(false);
  const unclearReason = req.category === "unclear" ? req.explanation.trim() : "";

  const save = async () => {
    setSaving(true);
    try {
      await api.updateRequirement(req.id, { title, value });
      const fresh = await api.getProject(projectId);
      onSaved(fresh);
      setEditing(false);
      push({ title: "Requirement updated", tone: "success" });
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

  const remove = async () => {
    try {
      await api.updateRequirement(req.id, { category: "excluded" });
      const fresh = await api.getProject(projectId);
      onSaved(fresh);
      push({ title: "Moved out of scope", tone: "info" });
    } catch {
      push({ title: "Could not update", tone: "error" });
    }
  };

  return (
    <Expandable
      open={open}
      onToggle={onToggle}
      summary={
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-[14px] font-medium text-ink">{req.title}</span>
          {req.category === "confirmed" &&
          req.value &&
          req.value !== "Requested" ? (
            <span className="text-[13px] text-muted">· {req.value}</span>
          ) : null}
          {req.origin === "manual" ? <Badge>Edited</Badge> : null}
          <span className="mono ml-auto hidden text-[12px] uppercase tracking-wider text-faint sm:inline">
            {req.field.replace(/_/g, " ")}
          </span>
          {unclearReason && (
            <span className="w-full text-[13px] leading-relaxed text-muted">
              <span className="font-medium text-ink">Why it’s unclear</span>
              {" — "}{unclearReason}
            </span>
          )}
          {!open && req.quote ? (
            <span className="w-full truncate text-[12px] italic text-faint sm:hidden">
              &ldquo;{req.quote}&rdquo;
            </span>
          ) : null}
        </div>
      }
    >
      <div className="space-y-2.5">
        {req.quote ? (
          <Evidence quote={req.quote} />
        ) : (
          <p className="text-[12px] text-faint">
            No quotation: the request does not address this. Nothing was
            invented to fill the gap.
          </p>
        )}

        {req.explanation && !unclearReason ? (
          <p className="text-[13px] leading-relaxed text-muted">
            {req.explanation}
          </p>
        ) : null}

        {editing ? (
          <div className="space-y-2 rounded-lg border border-line bg-bg/40 p-2.5">
            <div>
              <label className="mb-1 block text-[12px] uppercase tracking-wider text-faint">
                Title
              </label>
              <Input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="h-8 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] uppercase tracking-wider text-faint">
                Value
              </label>
              <Input
                value={value}
                onChange={(e) => setValue(e.target.value)}
                className="h-8 text-xs"
              />
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="primary"
                loading={saving}
                onClick={save}
              >
                Save
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setEditing(false)}
              >
                Cancel
              </Button>
              <span className="ml-auto text-[12px] text-faint">
                Manual edits are marked in the brief.
              </span>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-1">
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
              <Pencil className="h-3 w-3" /> Edit
            </Button>
            {req.category !== "excluded" ? (
              <Button size="sm" variant="ghost" onClick={remove}>
                <Trash2 className="h-3 w-3" /> Out of scope
              </Button>
            ) : null}
            {req.quote ? (
              <CopyButton text={req.quote} label="Copy quote" />
            ) : null}
          </div>
        )}
      </div>
    </Expandable>
  );
}

"use client";

import * as React from "react";
import {
  ChevronsDownUp, ChevronsUpDown, FileEdit, ListChecks, Pencil, RotateCw, Trash2, X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Category, Project, Requirement } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge, Button, Card, Input, SectionLabel, Textarea } from "@/components/ui/primitives";
import {
  Alert, CategoryBadge, CopyButton, Evidence, Expandable, SearchField, categoryMeta,
} from "@/components/bits";
import { PasteBox } from "@/components/paste-box";
import { useToast } from "@/components/ui/toast";

const ORDER: Category[] = ["confirmed", "unclear", "missing", "excluded"];

const SECTION_COPY: Record<Category, string> = {
  confirmed: "Stated plainly. Each one is backed by an exact quotation.",
  unclear: "Present, but vague or conditional. It needs a decision, not a guess.",
  missing: "Not addressed at all. No quotation exists because nothing was said.",
  excluded: "Explicitly ruled out. It stays out of the brief.",
};

export function RequestTab({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const { push } = useToast();
  const [editing, setEditing] = React.useState(false);
  const [draft, setDraft] = React.useState(project.request.text);
  const [busy, setBusy] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState<Record<string, boolean>>({});

  const hasRequest = project.request.text.length > 0;

  const grouped = React.useMemo(() => {
    const q = query.trim().toLowerCase();
    return ORDER.map((category) => ({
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
  }, [project.requirements, query]);

  const analyse = async (text: string) => {
    setBusy(true);
    try {
      const p = await api.analyzeRequest(project.id, text);
      onChange(p);
      setEditing(false);
      push({ title: "Request analysed", description: summaryFor(p), tone: "success" });
    } catch (e) {
      push({ title: "Analysis failed", description: e instanceof Error ? e.message : "", tone: "error" });
    } finally {
      setBusy(false);
    }
  };

  const reanalyze = async () => {
    setBusy(true);
    try {
      const p = await api.reanalyze(project.id);
      onChange(p);
      push({ title: "Re-analysed", description: summaryFor(p), tone: "success" });
    } catch (e) {
      push({ title: "Could not re-analyse", description: e instanceof Error ? e.message : "", tone: "error" });
    } finally {
      setBusy(false);
    }
  };

  if (!hasRequest && !editing) {
    return (
      <div className="mx-auto max-w-2xl">
        <PasteBox
          onSubmit={analyse}
          loading={busy}
          submitLabel="Analyse request"
          placeholder="Paste the client's message as received. Vague or missing details will be flagged automatically."
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <SectionLabel>Original client request</SectionLabel>
            <div className="flex items-center gap-1">
              <CopyButton text={project.request.text} label="Copy" />
              <Button variant="ghost" size="sm" onClick={() => { setDraft(project.request.text); setEditing((e) => !e); }}>
                {editing ? <X className="h-3.5 w-3.5" /> : <FileEdit className="h-3.5 w-3.5" />}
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
                className="bg-bg/60 text-[13px]"
                aria-label="Edit the client request"
              />
              <p className="mt-2 text-[11px] leading-relaxed text-faint">
                Editing keeps the previous version as an immutable snapshot. Requirements are rebuilt from the new
                text; answers already received from the client are preserved.
              </p>
              <div className="mt-2 flex items-center gap-2">
                <Button variant="primary" size="sm" loading={busy} onClick={() => analyse(draft)}>
                  <RotateCw className="h-3.5 w-3.5" /> Save and re-analyse
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
                <span className="mono ml-auto text-[10px] text-faint">{draft.trim().length} chars</span>
              </div>
            </Card>
          ) : (
            <Card className="p-4">
              <p className="whitespace-pre-wrap text-[13.5px] leading-[1.75] text-ink/90">
                {project.request.text}
              </p>
              <div className="mt-4 flex items-center justify-between border-t border-line/70 pt-2.5">
                <span className="mono text-[10px] text-faint">
                  snapshot #{project.request.seq} · {project.request.text.length} chars
                </span>
                <Button variant="ghost" size="sm" onClick={reanalyze} loading={busy}>
                  <RotateCw className="h-3.5 w-3.5" /> Re-analyse
                </Button>
              </div>
            </Card>
          )}

          <Card className="p-3">
            <div className="flex items-center gap-2">
              <ListChecks className="h-3.5 w-3.5 text-faint" />
              <p className="text-[11.5px] font-medium text-ink">Analysis summary</p>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-muted">
              Confirmed items are backed by an exact quote. Vague or conditional wording is marked Unclear, and
              unaddressed details are listed as Missing.
            </p>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {ORDER.map((c) => {
                const n = project.requirements.filter((r) => r.category === c && r.status !== "superseded").length;
                if (c === "excluded" && n === 0) return null;
                return <CategoryBadge key={c} category={c} count={n} />;
              })}
            </div>
            <p className="mono mt-2 text-[10px] text-faint">
              Engine: {project.analysis_model === "rules-engine" ? "deterministic rules (no AI call)"
                : project.analysis_model || "not run yet"}
            </p>
          </Card>
        </div>

        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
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
                grouped.forEach(({ category, items }) => {
                  if (items.length) next[category] = true;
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
              This request produced no findings. Try pasting a longer, more concrete message.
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
                      category === "missing" && "text-info",
                      category === "excluded" && "text-danger",
                    )}
                  />
                  <h3 id={`sec-${category}`} className="text-[12.5px] font-medium text-ink">
                    {meta.label}
                  </h3>
                  <span className="mono text-[11px] text-faint">{items.length}</span>
                  <span className="hidden truncate text-[11px] text-faint sm:block">— {SECTION_COPY[category]}</span>
                </div>

                {items.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-line px-3 py-3 text-[11.5px] text-faint">
                    Nothing here.
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    {items.map((r) => (
                      <RequirementCard
                        key={r.id}
                        req={r}
                        open={!!open[r.id]}
                        onToggle={() => setOpen((o) => ({ ...o, [r.id]: !o[r.id] }))}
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

function summaryFor(p: Project): string {
  const c = p.requirements.filter((r) => r.category === "confirmed").length;
  const u = p.requirements.filter((r) => r.category === "unclear").length;
  const m = p.requirements.filter((r) => r.category === "missing").length;
  return `${c} confirmed · ${u} unclear · ${m} missing · ${p.questions.length} questions ready`;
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

  const save = async () => {
    setSaving(true);
    try {
      await api.updateRequirement(req.id, { title, value });
      const fresh = await api.getProject(projectId);
      onSaved(fresh);
      setEditing(false);
      push({ title: "Requirement updated", tone: "success" });
    } catch (e) {
      push({ title: "Could not save", description: e instanceof Error ? e.message : "", tone: "error" });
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
          <span className="text-[13px] font-medium text-ink">{req.title}</span>
          {req.category === "confirmed" && req.value && req.value !== "Requested" ? (
            <span className="text-[12px] text-muted">· {req.value}</span>
          ) : null}
          {req.origin === "llm" ? <Badge tone="info">AI</Badge> : null}
          {req.origin === "manual" ? <Badge>Edited</Badge> : null}
          <span className="mono ml-auto hidden text-[10px] uppercase tracking-wider text-faint sm:inline">
            {req.field.replace(/_/g, " ")}
          </span>
          {!open && req.quote ? (
            <span className="w-full truncate text-[11.5px] italic text-faint sm:hidden">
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
          <p className="text-[11.5px] text-faint">
            No quotation: the request does not address this. Nothing was invented to fill the gap.
          </p>
        )}

        {req.explanation ? (
          <p className="text-[12px] leading-relaxed text-muted">{req.explanation}</p>
        ) : null}

        {editing ? (
          <div className="space-y-2 rounded-lg border border-line bg-bg/40 p-2.5">
            <div>
              <label className="mb-1 block text-[10px] uppercase tracking-wider text-faint">Title</label>
              <Input value={title} onChange={(e) => setTitle(e.target.value)} className="h-8 text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] uppercase tracking-wider text-faint">Value</label>
              <Input value={value} onChange={(e) => setValue(e.target.value)} className="h-8 text-xs" />
            </div>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="primary" loading={saving} onClick={save}>
                Save
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                Cancel
              </Button>
              <span className="ml-auto text-[10px] text-faint">Manual edits are marked in the brief.</span>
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
            {req.quote ? <CopyButton text={req.quote} label="Copy quote" /> : null}
          </div>
        )}
      </div>
    </Expandable>
  );
}

"use client";

import * as React from "react";
import {
  ArrowDownRight, ArrowUpRight, ChevronDown, History, MessagesSquare,
} from "lucide-react";
import type { Project } from "@/lib/types";
import { cn, dateLabel } from "@/lib/utils";
import { Badge, Button, Card, SectionLabel } from "@/components/ui/primitives";
import { EmptyState, Evidence, SearchField } from "@/components/bits";

export function ResponsesTab({ project }: { project: Project }) {
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState<Record<string, boolean>>({});

  const responses = project.responses.filter((r) => {
    const s = query.trim().toLowerCase();
    if (!s) return true;
    return [r.text, r.summary].join(" ").toLowerCase().includes(s);
  });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-2">
          <History className="h-3.5 w-3.5 text-faint" />
          <h2 className="text-[12.5px] font-medium text-ink">Client response history</h2>
          <span className="mono text-[11px] text-faint">{project.responses.length}</span>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          <SearchField value={query} onChange={setQuery} placeholder="Search responses" className="w-52" />
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              const next: Record<string, boolean> = {};
              responses.forEach((r) => (next[r.id] = true));
              setOpen(next);
            }}
          >
            Expand all
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setOpen({})}>
            Collapse all
          </Button>
        </div>
      </div>

      <p className="text-[11px] leading-relaxed text-faint">
        Only subsequent client messages appear here — not your own edits, the original request or approved brief
        versions. Each entry keeps the exact wording that produced every answer and decision.
      </p>

      {responses.length === 0 ? (
        <EmptyState
          icon={MessagesSquare}
          title={query ? "No responses match" : "No client replies yet"}
          description={
            query
              ? "Try a shorter search term."
              : "Paste the client’s next message in Checklist. It will be stored here with everything it changed."
          }
        />
      ) : (
        <div className="space-y-2">
          {responses.map((r) => {
            const answers = project.questions.filter((q) => q.answer_response_id === r.id);
            const changes = project.scope_changes.filter((c) => c.response_id === r.id);
            const conflicts = project.conflicts.filter((c) => c.response_id === r.id);
            const isOpen = !!open[r.id];

            return (
              <Card key={r.id} className={cn("overflow-hidden", isOpen && "border-line-strong")}>
                <button
                  onClick={() => setOpen((o) => ({ ...o, [r.id]: !o[r.id] }))}
                  aria-expanded={isOpen}
                  className="flex w-full items-start gap-3 p-3.5 text-left transition-colors hover:bg-raised/30"
                >
                  <span className="mono mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-line bg-bg text-[10px] text-faint">
                    #{r.seq}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="text-[12.5px] font-medium text-ink">{r.summary || "Client message"}</span>
                      <span className="text-[11px] text-faint">{dateLabel(r.created_at)}</span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[12px] leading-relaxed text-muted">{r.text}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {answers.length ? <Badge tone="accent">{answers.length} answered</Badge> : null}
                      {changes.length ? <Badge tone="info">{changes.length} scope</Badge> : null}
                      {conflicts.length ? <Badge tone="warn">{conflicts.length} conflict</Badge> : null}
                      {!answers.length && !changes.length && !conflicts.length ? (
                        <Badge>No change detected</Badge>
                      ) : null}
                    </div>
                  </div>
                  <ChevronDown className={cn("mt-1 h-4 w-4 shrink-0 text-faint transition-transform", isOpen && "rotate-180")} />
                </button>

                {isOpen ? (
                  <div className="animate-fade-in space-y-4 border-t border-line/70 p-4">
                    <div>
                      <SectionLabel>Original wording</SectionLabel>
                      <p className="mt-1.5 whitespace-pre-wrap rounded-lg border border-line bg-bg/40 p-3 text-[12.5px] leading-relaxed text-ink/90">
                        {r.text}
                      </p>
                    </div>

                    {answers.length ? (
                      <div>
                        <SectionLabel>Answers matched</SectionLabel>
                        <ul className="mt-1.5 space-y-1.5">
                          {answers.map((q) => (
                            <li key={q.id} className="rounded-lg border border-line bg-bg/30 p-2.5">
                              <p className="text-[11px] text-faint">{q.text}</p>
                              <p className="mt-1 text-[12.5px] text-ink">
                                <span className="mono mr-1.5 text-[10px] text-accent">{q.code}</span>
                                {q.answer}
                              </p>
                              {q.answer_quote ? <Evidence quote={q.answer_quote} className="mt-1 block" /> : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}

                    {changes.length ? (
                      <div>
                        <SectionLabel>Scope decisions</SectionLabel>
                        <ul className="mt-1.5 space-y-1">
                          {changes.map((c) => (
                            <li key={c.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-bg/30 px-2.5 py-1.5">
                              {c.change_type === "add" ? (
                                <ArrowUpRight className="h-3 w-3 text-accent" />
                              ) : (
                                <ArrowDownRight className="h-3 w-3 text-danger" />
                              )}
                              <span className="text-[12px] text-ink">{c.feature_name}</span>
                              <Badge
                                tone={
                                  c.decision === "yes" ? "accent" : c.decision === "no" ? "danger" : c.decision === "later" ? "info" : "warn"
                                }
                              >
                                {c.decision === "pending" ? "undecided" : c.decision}
                              </Badge>
                              {c.price_impact_paise ? (
                                <span className="mono text-[11px] text-faint">{c.price_impact_label}</span>
                              ) : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}

                    {conflicts.length ? (
                      <div>
                        <SectionLabel>Conflicts raised</SectionLabel>
                        <ul className="mt-1.5 space-y-1">
                          {conflicts.map((c) => (
                            <li key={c.id} className="rounded-lg border border-warn/25 bg-warn/[0.05] px-2.5 py-1.5 text-[12px] text-ink">
                              {c.field.replace(/_/g, " ")}: {c.previous_value} → {c.new_value}
                              <Badge tone={c.status === "open" ? "warn" : "neutral"} className="ml-2">
                                {c.status}
                              </Badge>
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

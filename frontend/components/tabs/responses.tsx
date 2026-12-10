"use client";

import * as React from "react";
import {
  ArrowDownRight,
  ArrowUpRight,
  ChevronDown,
  History,
  MessagesSquare,
} from "lucide-react";
import type { Project } from "@/lib/types";
import { cn, dateLabel, inr } from "@/lib/utils";
import { Badge, Button, Card, SectionLabel } from "@/components/ui/primitives";
import { EmptyState, Evidence, SearchField } from "@/components/bits";

export function ResponsesTab({ project }: { project: Project }) {
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState<Record<string, boolean>>({});

  const [filter, setFilter] = React.useState("all");
  const responses = project.responses
    .filter(
      (r) =>
        filter === "all" ||
        (filter === "conflicts"
          ? project.conflicts.some((c) => c.response_id === r.id)
          : project.scope_changes.some((c) => c.response_id === r.id)),
    )
    .filter((r) => {
      const s = query.trim().toLowerCase();
      if (!s) return true;
      return [
        r.text,
        r.summary,
        JSON.stringify(r.analysis),
        ...project.scope_changes
          .filter((c) => c.response_id === r.id)
          .map((c) => `${c.feature_name} ${c.description}`),
      ]
        .join(" ")
        .toLowerCase()
        .includes(s);
    });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-2">
          <History className="h-3.5 w-3.5 text-faint" />
          <h2 className="text-[13px] font-medium text-ink">
            Client response history
          </h2>
          <span className="mono text-[12px] text-faint">
            {project.responses.length}
          </span>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          <select
            aria-label="Filter responses"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="h-10 rounded-xl border border-line bg-white px-3 text-sm"
          >
            <option value="all">All responses</option>
            <option value="conflicts">With conflicts</option>
            <option value="scope">With scope changes</option>
          </select>
          <SearchField
            value={query}
            onChange={setQuery}
            placeholder="Search responses"
            className="w-52"
          />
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

      <p className="text-[12px] leading-relaxed text-faint">
        Only subsequent client messages appear here — not your own edits, the
        original request or approved brief versions. Each entry keeps the exact
        wording that produced every answer and decision.
      </p>

      {responses.length === 0 ? (
        <EmptyState
          icon={MessagesSquare}
          title={query ? "No responses match" : "No client replies yet"}
          description={
            query
              ? "Try a shorter search term."
              : "Paste the client’s next message in Clarification. It will be stored here with everything it changed."
          }
        />
      ) : (
        <div className="space-y-4 border-l-2 border-[#d9e2f4] pl-4 sm:pl-7">
          {responses.map((r) => {
            const liveAnswers = project.questions.filter(
              (q) => q.answer_response_id === r.id,
            );
            const answers = r.analysis?.answered?.length
              ? r.analysis.answered.map((a) => ({
                  id: a.question_id,
                  text: a.text,
                  answer: a.answer,
                  code: a.code,
                  answer_quote:
                    liveAnswers.find((q) => q.id === a.question_id)
                      ?.answer_quote ?? "",
                }))
              : liveAnswers;
            const changes = project.scope_changes.filter(
              (c) => c.response_id === r.id,
            );
            const conflicts = project.conflicts.filter(
              (c) => c.response_id === r.id,
            );
            const isOpen = !!open[r.id];

            return (
              <Card
                key={r.id}
                className={cn(
                  "overflow-hidden",
                  isOpen && "border-line-strong",
                )}
              >
                <button
                  onClick={() => setOpen((o) => ({ ...o, [r.id]: !o[r.id] }))}
                  aria-expanded={isOpen}
                  className="flex w-full items-start gap-3 p-3.5 text-left transition-colors hover:bg-raised/30"
                >
                  <span className="mono mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-line bg-bg text-[12px] text-faint">
                    #{r.seq}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="text-[13px] font-medium text-ink">
                        {r.summary || "Client message"}
                      </span>
                      <span className="text-[12px] text-faint">
                        {dateLabel(r.created_at)}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[13px] leading-relaxed text-muted">
                      {r.text}
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {answers.length ? (
                        <Badge tone="accent">{answers.length} answered</Badge>
                      ) : null}
                      {changes.length ? (
                        <Badge tone="info">{changes.length} scope</Badge>
                      ) : null}
                      {conflicts.length ? (
                        <Badge tone="warn">{conflicts.length} conflict</Badge>
                      ) : null}
                      {!answers.length &&
                      !changes.length &&
                      !conflicts.length ? (
                        <Badge>No change detected</Badge>
                      ) : null}
                    </div>
                  </div>
                  <ChevronDown
                    className={cn(
                      "mt-1 h-4 w-4 shrink-0 text-faint transition-transform",
                      isOpen && "rotate-180",
                    )}
                  />
                </button>

                {isOpen ? (
                  <div className="animate-fade-in space-y-4 border-t border-line/70 p-4">
                    <div>
                      <SectionLabel>Original wording</SectionLabel>
                      <p className="mt-1.5 whitespace-pre-wrap rounded-lg border border-line bg-bg/40 p-3 text-[13px] leading-relaxed text-ink/90">
                        {r.text}
                      </p>
                    </div>

                    {answers.length ? (
                      <div>
                        <SectionLabel>Answers matched</SectionLabel>
                        <ul className="mt-1.5 space-y-1.5">
                          {answers.map((q) => (
                            <li
                              key={q.id}
                              className="rounded-lg border border-line bg-bg/30 p-2.5"
                            >
                              <p className="text-[12px] text-faint">{q.text}</p>
                              <p className="mt-1 text-[13px] text-ink">
                                <span className="mono mr-1.5 text-[12px] text-accent">
                                  {q.code}
                                </span>
                                {q.answer}
                              </p>
                              {q.answer_quote ? (
                                <Evidence
                                  quote={q.answer_quote}
                                  className="mt-1 block"
                                />
                              ) : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}

                    {!!r.analysis?.new_questions?.length && (
                      <div>
                        <SectionLabel>New questions generated</SectionLabel>
                        <ul className="mt-2 space-y-2">
                          {r.analysis.new_questions.map((q) => (
                            <li key={q} className="text-sm text-muted">
                              {q}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <p className="rounded-xl bg-[#e7f1ed] p-3 text-sm">
                      Applied estimate change{" "}
                      <strong className="ml-2">
                        {inr(
                          changes.reduce(
                            (n, c) => n + (c.applied_cost_delta ?? 0),
                            0,
                          ),
                        )}
                      </strong>
                    </p>
                    {changes.length ? (
                      <div>
                        <SectionLabel>Scope decisions</SectionLabel>
                        <ul className="mt-1.5 space-y-1">
                          {changes.map((c) => (
                            <li
                              key={c.id}
                              className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-bg/30 px-2.5 py-1.5"
                            >
                              {c.change_type === "add" ? (
                                <ArrowUpRight className="h-3 w-3 text-accent" />
                              ) : (
                                <ArrowDownRight className="h-3 w-3 text-danger" />
                              )}
                              <span className="text-[13px] text-ink">
                                {c.feature_name}
                              </span>
                              <Badge
                                tone={
                                  c.decision === "yes"
                                    ? "accent"
                                    : c.decision === "no"
                                      ? "danger"
                                      : c.decision === "later"
                                        ? "info"
                                        : "warn"
                                }
                              >
                                {c.decision === "pending"
                                  ? "undecided"
                                  : c.decision}
                              </Badge>
                              {c.price_impact_paise ? (
                                <span className="mono text-[12px] text-faint">
                                  {c.price_impact_label}
                                </span>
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
                            <li
                              key={c.id}
                              className="rounded-lg border border-warn/25 bg-warn/[0.05] px-2.5 py-1.5 text-[13px] text-ink"
                            >
                              {c.field.replace(/_/g, " ")}: {c.previous_value} →{" "}
                              {c.new_value}
                              <Badge
                                tone={c.status === "open" ? "warn" : "neutral"}
                                className="ml-2"
                              >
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

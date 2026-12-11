"use client";

import * as React from "react";
import {
  ArrowRight,
  CheckCircle2,
  CircleDashed,
  Coins,
  FileText,
  MessagesSquare,
  ShieldQuestion,
  TriangleAlert,
} from "lucide-react";
import type { Project } from "@/lib/types";
import { compactInr, inr, timeAgo } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Progress,
  SectionLabel,
} from "@/components/ui/primitives";
import { CategoryBadge, EmptyState } from "@/components/bits";

type Tab =
  "overview" | "request" | "clarification" | "responses" | "costs" | "brief";

export function OverviewTab({
  project,
  onGoTo,
}: {
  project: Project;
  onGoTo: (t: Tab) => void;
}) {
  const confirmed = project.requirements.filter(
    (r) => r.category === "confirmed" && r.status === "active",
  );
  const unclear = project.requirements.filter(
    (r) => r.category === "unclear" && r.status === "active",
  );
  const missing = project.requirements.filter(
    (r) => r.category === "missing" && r.status === "active",
  );
  const openQ = project.questions.filter(
    (q) => q.status === "open" && !q.dismissed,
  );
  const conflicts = project.conflicts.filter((c) => c.status === "open");
  const pending = project.scope_changes.filter((c) =>
    ["pending", "later"].includes(c.decision),
  );

  const next = (() => {
    if (!project.request.text)
      return {
        label: "Paste the client request",
        detail: "Nothing can be reviewed until the original message is in.",
        tab: "request" as Tab,
        cta: "Open client request",
      };
    if (conflicts.length)
      return {
        label: `${conflicts.length} contradiction${conflicts.length > 1 ? "s" : ""} to resolve`,
        detail:
          "The client gave two different answers. Choose which one is current.",
        tab: "clarification" as Tab,
        cta: "Resolve now",
      };
    if (pending.length)
      return {
        label: `${pending.length} scope change${pending.length > 1 ? "s" : ""} awaiting your decision`,
        detail: "Nothing is applied until you choose Yes, No or Review later.",
        tab: "clarification" as Tab,
        cta: "Review changes",
      };
    if (openQ.length)
      return {
        label: `${openQ.length} question${openQ.length > 1 ? "s" : ""} to send`,
        detail:
          "Copy them, send them, then paste the reply back to close the loop.",
        tab: "clarification" as Tab,
        cta: "Copy questions",
      };
    if (!project.budget_paise)
      return {
        label: "Budget is still unknown",
        detail: "Add the client's budget to compare scope against it.",
        tab: "costs" as Tab,
        cta: "Set budget",
      };
    if (!project.versions.some((v) => v.status === "approved"))
      return {
        label: "Ready to record approval",
        detail:
          "Freeze this brief as an immutable version once the client agrees.",
        tab: "brief" as Tab,
        cta: "Open the brief",
      };
    return {
      label: "Approved and consistent",
      detail:
        "Further client messages will create a new draft, not overwrite the approved one.",
      tab: "brief" as Tab,
      cta: "View versions",
    };
  })();

  return (
    <div className="project-overview page-enter space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-3.5">
          <div className="flex items-center justify-between">
            <p className="text-2xs uppercase tracking-[0.16em] text-faint">
              Confirmed
            </p>
            <CheckCircle2 className="h-3.5 w-3.5 text-accent/70" />
          </div>
          <p className="mono mt-1.5 text-[22px] leading-none text-accent">
            {confirmed.length}
          </p>
          <p className="mt-1 text-[12px] text-faint">quoted from request</p>
        </Card>
        <Card className="p-3.5">
          <div className="flex items-center justify-between">
            <p className="text-2xs uppercase tracking-[0.16em] text-faint">
              Unclear
            </p>
            <ShieldQuestion className="h-3.5 w-3.5 text-warn/70" />
          </div>
          <p className="mono mt-1.5 text-[22px] leading-none text-warn">
            {unclear.length}
          </p>
          <p className="mt-1 text-[12px] text-faint">needs clarification</p>
        </Card>
        <Card className="p-3.5">
          <div className="flex items-center justify-between">
            <p className="text-2xs uppercase tracking-[0.16em] text-faint">
              Missing
            </p>
            <CircleDashed className="h-3.5 w-3.5 text-danger/70" />
          </div>
          <p className="mono mt-1.5 text-[22px] leading-none text-danger">
            {missing.length}
          </p>
          <p className="mt-1 text-[12px] text-faint">not mentioned yet</p>
        </Card>
        <Card className="p-3.5">
          <div className="flex items-center justify-between">
            <p className="text-2xs uppercase tracking-[0.16em] text-faint">
              Estimate
            </p>
            <Coins className="h-3.5 w-3.5 text-faint" />
          </div>
          <p className="mono mt-1.5 text-[22px] leading-none text-ink">
            {compactInr(project.totals.total_paise || null)}
          </p>
          <p className="mt-1 text-[12px] text-faint">
            {project.budget_paise
              ? `budget ${compactInr(project.budget_paise)}`
              : "no budget yet"}
          </p>
        </Card>
      </div>

      <div className="workspace-columns grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-3">
          <Card className="p-4">
            <SectionLabel>Next action</SectionLabel>
            <p className="mt-1.5 text-[15px] font-medium tracking-tight text-ink">
              {next.label}
            </p>
            <p className="mt-1 text-[13px] leading-relaxed text-muted">
              {next.detail}
            </p>
            <Button
              variant="primary"
              size="sm"
              className="mt-3"
              onClick={() => onGoTo(next.tab)}
            >
              {next.cta} <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <SectionLabel>Original client request</SectionLabel>
              <button
                onClick={() => onGoTo("request")}
                className="text-[12px] text-muted hover:text-ink"
              >
                Open
              </button>
            </div>
            <p className="mt-2 line-clamp-4 whitespace-pre-wrap text-[14px] leading-relaxed text-ink/85">
              {project.request.text || "No request stored yet."}
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              <CategoryBadge category="confirmed" count={confirmed.length} />
              <CategoryBadge category="unclear" count={unclear.length} />
              <CategoryBadge category="missing" count={missing.length} />
            </div>
          </Card>

          {confirmed.length ? (
            <Card className="p-4">
              <SectionLabel>Confirmed requirements</SectionLabel>
              <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
                {confirmed.slice(0, 8).map((r) => (
                  <li
                    key={r.id}
                    className="flex items-start gap-1.5 text-[13px] text-ink/90"
                  >
                    <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-accent/70" />
                    <span className="min-w-0">
                      {r.title}
                      {r.quote ? (
                        <span className="block truncate text-[12px] italic text-faint">
                          “{r.quote}”
                        </span>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>
              {confirmed.length > 8 ? (
                <button
                  onClick={() => onGoTo("request")}
                  className="mt-2 text-[12px] text-muted hover:text-ink"
                >
                  +{confirmed.length - 8} more
                </button>
              ) : null}
            </Card>
          ) : null}
        </div>

        <div className="space-y-3">
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <SectionLabel>Project health</SectionLabel>
              <span className="mono text-[12px] text-faint">
                {project.stats.progress}%
              </span>
            </div>
            <Progress value={project.stats.progress} className="mt-2" />
            <dl className="mt-3 space-y-2">
              <Row
                label="Open questions"
                value={openQ.length}
                tone={openQ.length ? "warn" : undefined}
                onClick={() => onGoTo("clarification")}
              />
              <Row
                label="Answered"
                value={
                  project.questions.filter((q) => q.status === "answered")
                    .length
                }
              />
              <Row
                label="Client responses"
                value={project.responses.length}
                onClick={() => onGoTo("responses")}
              />
              <Row
                label="Pending decisions"
                value={pending.length}
                tone={pending.length ? "warn" : undefined}
                onClick={() => onGoTo("clarification")}
              />
              <Row
                label="Approved versions"
                value={
                  project.versions.filter((v) => v.status === "approved").length
                }
                onClick={() => onGoTo("brief")}
              />
            </dl>
          </Card>

          <Card className="p-4">
            <SectionLabel>Key facts</SectionLabel>
            <dl className="mt-2 space-y-2 text-[13px]">
              <Fact
                label="Budget"
                value={
                  project.budget_paise
                    ? inr(project.budget_paise)
                    : "To be confirmed"
                }
                warn={!project.budget_paise}
              />
              <Fact
                label="Deadline"
                value={
                  project.requirements.find(
                    (r) =>
                      r.field === "deadline" &&
                      r.category === "confirmed" &&
                      r.status === "active",
                  )?.value ?? "To be confirmed"
                }
                warn={
                  !project.requirements.some(
                    (r) =>
                      r.field === "deadline" &&
                      r.category === "confirmed" &&
                      r.status === "active",
                  )
                }
              />
              <Fact
                label="Content"
                value={
                  project.requirements.find(
                    (r) =>
                      r.field === "content_ownership" &&
                      r.category === "confirmed" &&
                      r.status === "active",
                  )?.value ?? "To be confirmed"
                }
              />
              <Fact
                label="Hosting"
                value={
                  project.requirements.find(
                    (r) =>
                      r.field === "hosting" &&
                      r.category === "confirmed" &&
                      r.status === "active",
                  )?.value ?? "To be confirmed"
                }
              />
            </dl>
          </Card>

          {project.responses.length ? (
            <Card className="p-4">
              <div className="flex items-center gap-2">
                <MessagesSquare className="h-3.5 w-3.5 text-faint" />
                <SectionLabel>Latest client message</SectionLabel>
              </div>
              <p className="mt-2 line-clamp-3 text-[13px] leading-relaxed text-muted">
                {project.responses[0].text}
              </p>
              <div className="mt-2 flex items-center gap-2">
                <Badge>{timeAgo(project.responses[0].created_at)}</Badge>
                <button
                  onClick={() => onGoTo("responses")}
                  className="text-[12px] text-muted hover:text-ink"
                >
                  Open history
                </button>
              </div>
            </Card>
          ) : (
            <Card className="p-4">
              <div className="flex items-center gap-2">
                <TriangleAlert className="h-3.5 w-3.5 text-faint" />
                <SectionLabel>No client reply yet</SectionLabel>
              </div>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">
                Send the open questions, then paste the reply into
                Clarification. Answers are matched to questions with quotations,
                and new scope requests need your approval.
              </p>
            </Card>
          )}

          <Card className="p-4">
            <div className="flex items-center gap-2">
              <FileText className="h-3.5 w-3.5 text-faint" />
              <SectionLabel>Brief</SectionLabel>
            </div>
            <p className="mt-2 text-[13px] leading-relaxed text-muted">
              {project.brief
                ? `Draft v${project.brief.version_no} generated from ${confirmed.length} confirmed facts.`
                : "No draft yet."}
            </p>
            <Button
              variant="secondary"
              size="sm"
              className="mt-2.5"
              onClick={() => onGoTo("brief")}
            >
              Open brief
            </Button>
          </Card>
        </div>
      </div>

      {confirmed.length === 0 && project.request.text ? (
        <EmptyState
          icon={CircleDashed}
          title="No confirmed requirements yet"
          description="The request may be too short or entirely vague. Add the client's own wording and re-analyse."
          action={
            <Button variant="secondary" onClick={() => onGoTo("request")}>
              Edit request
            </Button>
          }
        />
      ) : null}
    </div>
  );
}

function Row({
  label,
  value,
  tone,
  onClick,
}: {
  label: string;
  value: number;
  tone?: "warn";
  onClick?: () => void;
}) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-[13px] text-muted">{label}</dt>
      <dd>
        <button
          onClick={onClick}
          disabled={!onClick}
          className={`mono text-[13px] ${tone === "warn" && value > 0 ? "text-warn" : "text-ink"} ${
            onClick ? "hover:underline" : ""
          }`}
        >
          {value}
        </button>
      </dd>
    </div>
  );
}

function Fact({
  label,
  value,
  warn,
}: {
  label: string;
  value: string;
  warn?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="shrink-0 text-muted">{label}</dt>
      <dd className={`text-right ${warn ? "text-warn" : "text-ink"}`}>
        {value}
      </dd>
    </div>
  );
}

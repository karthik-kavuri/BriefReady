"use client";

import * as React from "react";
import {
  ArrowRight,
  CheckCircle2,
  CircleDashed,
  FileText,
  MessagesSquare,
  TriangleAlert,
} from "lucide-react";
import type { Project } from "@/lib/types";
import { formatMoney, timeAgo } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Progress,
  SectionLabel,
} from "@/components/ui/primitives";
import { EmptyState } from "@/components/bits";

type Tab = "overview" | "request" | "clarification" | "responses" | "costs" | "brief";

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
        cta: "Add client prompt",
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
    if (!project.brief)
      return {
        label: "Brief has not been generated yet",
        detail: "Add enough confirmed details for the live project brief.",
        tab: "brief" as Tab,
        cta: "Open the brief",
      };
    if (!project.brief_shared)
      return {
        label: "Brief is ready to share",
        detail: "Enable live sharing so authorized clients see the latest saved revision.",
        tab: "brief" as Tab,
        cta: "Open the brief",
      };
    if (project.collaboration?.pending_briefs)
      return {
        label: `${project.collaboration.pending_briefs} client approval${project.collaboration.pending_briefs === 1 ? "" : "s"} pending`,
        detail: "Each client approves the exact current revision independently.",
        tab: "brief" as Tab,
        cta: "View approvals",
      };
    return {
      label: "Live brief is shared and current",
      detail: "Saved changes sync automatically and require fresh client approvals.",
      tab: "brief" as Tab,
      cta: "Open the brief",
    };
  })();

  return (
    <div className="project-overview page-enter space-y-5">
      <Card className="overflow-hidden p-0" aria-label="Project snapshot">
        <div className="grid divide-y divide-line sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4">
          <Snapshot label="Confirmed" value={confirmed.length} detail="requirements in scope" tone="bg-[#e3f0e9]" />
          <Snapshot label="Open questions" value={openQ.length} detail={openQ.length === 1 ? "waiting for an answer" : "waiting for answers"} tone="bg-[#fcf0da]" />
          <Snapshot label="Needs clarification" value={unclear.length + missing.length} detail="unclear or missing details" tone="bg-[#f6e6ed]" />
          <div className="min-w-0 bg-[#e7eefb] p-4 sm:p-5">
            <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted">Estimate</p>
            <p className="mono mt-2 text-[22px] font-semibold tracking-tight text-ink">
              {formatMoney(project.totals.total_paise || null, project.currency, project.currency_digits, true)}
            </p>
            <p className="mt-1 text-[12px] text-muted">
              {project.budget_paise
                ? `Budget ${formatMoney(project.budget_paise, project.currency, project.currency_digits, true)}`
                : "Budget not set"}
            </p>
          </div>
        </div>
      </Card>

      <div className="workspace-columns grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-5">
          <Card className="p-5">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <SectionLabel>Next action</SectionLabel>
                <h2 className="mt-2 text-[18px] font-semibold tracking-tight text-ink">
                  {next.label}
                </h2>
                <p className="mt-1.5 max-w-2xl text-[14px] leading-6 text-muted">
                  {next.detail}
                </p>
              </div>
              <Button
                variant="primary"
                size="sm"
                className="shrink-0 self-start"
                onClick={() => onGoTo(next.tab)}
              >
                {next.cta} <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </Card>

          <Card className="p-5">
            <div className="flex items-center justify-between gap-3">
              <SectionLabel>Original client request</SectionLabel>
              <button
                onClick={() => onGoTo("clarification")}
                className="text-[12px] font-medium text-muted underline-offset-2 hover:text-ink hover:underline"
              >
                Open
              </button>
            </div>
            <p className="mt-3 line-clamp-5 whitespace-pre-wrap text-[14px] leading-7 text-ink/85">
              {project.request.text || "No request stored yet."}
            </p>
          </Card>

          {confirmed.length ? (
            <Card className="p-5">
              <div className="flex items-center justify-between gap-3">
                <SectionLabel>Confirmed requirements</SectionLabel>
                <span className="text-[12px] text-muted">{confirmed.length} total</span>
              </div>
              <ul className="mt-3 grid min-w-0 grid-cols-[minmax(0,1fr)] gap-x-6 gap-y-3 sm:grid-cols-2">
                {confirmed.slice(0, 8).map((r) => (
                  <li
                    key={r.id}
                    className="flex min-w-0 items-start gap-2 text-[13px] leading-6 text-ink/90"
                  >
                    <CheckCircle2 className="mt-1 h-3.5 w-3.5 shrink-0 text-accent/70" />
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
                  onClick={() => onGoTo("clarification")}
                  className="mt-3 text-[12px] font-medium text-muted underline-offset-2 hover:text-ink hover:underline"
                >
                  View {confirmed.length - 8} more
                </button>
              ) : null}
            </Card>
          ) : null}
        </div>

        <div className="space-y-4">
          <Card className="p-5">
            <div className="flex items-center justify-between gap-3">
              <SectionLabel>Project health</SectionLabel>
              <span className="mono text-[12px] text-muted">{project.stats.progress}%</span>
            </div>
            <Progress value={project.stats.progress} className="mt-3" />
            <dl className="mt-4 space-y-2.5">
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
            </dl>
          </Card>

          <Card className="p-5">
            <SectionLabel>Key facts</SectionLabel>
            <dl className="mt-3 space-y-3 text-[13px]">
              <Fact
                label="Budget"
                value={
                  project.budget_paise
                    ? formatMoney(project.budget_paise, project.currency, project.currency_digits)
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
            <Card className="p-5">
              <div className="flex items-center gap-2">
                <MessagesSquare className="h-3.5 w-3.5 text-faint" />
                <SectionLabel>Latest client message</SectionLabel>
              </div>
              <p className="mt-3 line-clamp-3 text-[13px] leading-6 text-muted">
                {project.responses[0].text}
              </p>
              <div className="mt-3 flex items-center gap-2">
                <Badge>{timeAgo(project.responses[0].created_at)}</Badge>
                <button
                  onClick={() => onGoTo("responses")}
                  className="text-[12px] font-medium text-muted underline-offset-2 hover:text-ink hover:underline"
                >
                  Open history
                </button>
              </div>
            </Card>
          ) : (
            <Card className="p-5">
              <div className="flex items-center gap-2">
                <TriangleAlert className="h-3.5 w-3.5 text-faint" />
                <SectionLabel>No client reply yet</SectionLabel>
              </div>
              <p className="mt-3 text-[13px] leading-6 text-muted">
                Send the open questions, then paste the reply into
                Clarification. Answers are matched to questions with quotations,
                and new scope requests need your approval.
              </p>
            </Card>
          )}

          <Card className="p-5">
            <div className="flex items-center gap-2">
              <FileText className="h-3.5 w-3.5 text-faint" />
              <SectionLabel>Brief</SectionLabel>
            </div>
            <p className="mt-3 text-[13px] leading-6 text-muted">
              {project.brief
                ? `Draft generated from ${confirmed.length} confirmed facts.`
                : "No draft yet."}
            </p>
            <Button
              variant="secondary"
              size="sm"
              className="mt-3"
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
            <Button variant="secondary" onClick={() => onGoTo("clarification")}>
              Edit request
            </Button>
          }
        />
      ) : null}
    </div>
  );
}

function Snapshot({ label, value, detail, tone }: { label: string; value: number; detail: string; tone?: string }) {
  return (
    <div className={`min-w-0 p-4 sm:p-5 ${tone ?? ""}`.trim()}>
      <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted">{label}</p>
      <p className="mono mt-2 text-[22px] font-semibold tracking-tight text-ink">{value}</p>
      <p className="mt-1 text-[12px] text-muted">{detail}</p>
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

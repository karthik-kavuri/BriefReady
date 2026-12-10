"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import * as React from "react";
import {
  ArrowLeft, ClipboardList, Coins, FileText, History, LayoutPanelTop, MessagesSquare, RefreshCw,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge, Button, Card, Skeleton } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { OverviewTab } from "@/components/tabs/overview";
import { RequestTab } from "@/components/tabs/request";
import { ClarificationTab } from "@/components/tabs/clarification";
import { ResponsesTab } from "@/components/tabs/responses";
import { CostsTab } from "@/components/tabs/costs";
import { BriefTab } from "@/components/tabs/brief";

const TABS = [
  { id: "overview", label: "Overview", icon: LayoutPanelTop },
  { id: "request", label: "Client Request", icon: ClipboardList },
  { id: "clarification", label: "Checklist", icon: MessagesSquare },
  { id: "responses", label: "Response History", icon: History },
  { id: "costs", label: "Cost Estimation", icon: Coins },
  { id: "brief", label: "Project Brief", icon: FileText },
] as const;

type TabId = (typeof TABS)[number]["id"];

const STATUS: Record<string, { label: string; tone: "neutral" | "accent" | "warn" }> = {
  draft: { label: "Draft", tone: "neutral" },
  analyzed: { label: "Analysed", tone: "neutral" },
  clarifying: { label: "Clarifying", tone: "warn" },
  priced: { label: "Estimated", tone: "neutral" },
  approved: { label: "Approved", tone: "accent" },
};

function badgeCount(tab: TabId, project: Project): number {
  switch (tab) {
    case "clarification":
      return (
        project.questions.filter((q) => q.status === "open" && !q.dismissed).length +
        project.conflicts.filter((c) => c.status === "open").length +
        project.scope_changes.filter((c) => c.decision === "pending").length
      );
    case "responses":
      return project.responses.length;
    case "costs":
      return project.pricing.length;
    default:
      return 0;
  }
}

export default function ProjectPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const id = params.id;
  const { push } = useToast();

  const [project, setProject] = React.useState<Project | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [tab, setTab] = React.useState<TabId>((searchParams.get("tab") as TabId) || "overview");

  const refresh = React.useCallback(async () => {
    try {
      const p = await api.getProject(id);
      setProject(p);
      setError(null);
      return p;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load this project");
      return null;
    }
  }, [id]);

  React.useEffect(() => {
    refresh();
  }, [refresh]);

  const changeTab = (next: TabId) => {
    setTab(next);
    const url = new URL(window.location.href);
    url.searchParams.set("tab", next);
    window.history.replaceState({}, "", url.toString());
  };

  if (error) {
    return (
      <div className="mx-auto w-full max-w-[1180px] px-4 py-10 sm:px-6">
        <Card className="p-6 text-center">
          <p className="text-[14px] font-medium text-ink">{error}</p>
          <p className="mx-auto mt-1 max-w-md text-[13px] leading-relaxed text-muted">
            Projects belong to the anonymous session in this browser. If you cleared site data or opened this
            link elsewhere, the project is not reachable.
          </p>
          <Link href="/projects" className="mt-4 inline-block">
            <Button variant="secondary">
              <ArrowLeft className="h-3.5 w-3.5" /> Back to projects
            </Button>
          </Link>
        </Card>
      </div>
    );
  }

  if (!project) {
    return (
      <div className="mx-auto w-full max-w-[1180px] px-4 py-6 sm:px-6">
        <div className="mb-6 space-y-2">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-6 w-1/3" />
        </div>
        <Skeleton className="mb-4 h-9 w-full max-w-xl" />
        <div className="grid gap-3 sm:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Card key={i} className="space-y-2 p-4">
              <Skeleton className="h-2.5 w-1/2" />
              <Skeleton className="h-5 w-1/3" />
            </Card>
          ))}
        </div>
      </div>
    );
  }

  const status = STATUS[project.status] ?? { label: project.status, tone: "neutral" as const };

  return (
    <div className="mx-auto w-full max-w-[1180px] px-4 pb-16 pt-5 sm:px-6 lg:px-8">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] text-faint">
            <Link href="/projects" className="hover:text-muted">
              Projects
            </Link>
            <span aria-hidden>/</span>
            <span className="mono truncate">{project.id.slice(0, 8)}</span>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="truncate text-[20px] font-semibold tracking-tight">{project.name}</h1>
            <Badge tone={status.tone}>{status.label}</Badge>
            {project.brief?.stale ? <Badge tone="warn">Brief out of date</Badge> : null}
          </div>
          <p className="mt-1 text-[12px] text-faint">
            {project.client_name || "No client name"} ·{" "}
            {project.request.versions > 0
              ? `${project.request.versions} request version${project.request.versions > 1 ? "s" : ""}`
              : "No request yet"}{" "}
            · {project.responses.length} client response{project.responses.length === 1 ? "" : "s"}
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={async () => {
            await refresh();
            push({ title: "Workspace refreshed", tone: "info" });
          }}
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      </div>

      <nav
        className="-mx-1 mb-5 flex flex-wrap gap-1 border-b border-line pb-px"
        aria-label="Project sections"
      >
        {TABS.map(({ id: tid, label, icon: Icon }) => {
          const active = tab === tid;
          const count = badgeCount(tid, project);
          return (
            <button
              key={tid}
              onClick={() => changeTab(tid)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative flex shrink-0 items-center gap-1.5 rounded-t-lg px-3 py-2 text-[12.5px] transition-colors",
                active ? "text-ink" : "text-muted hover:bg-raised/50 hover:text-ink",
              )}
            >
              <Icon className={cn("h-3.5 w-3.5", active ? "text-accent" : "text-faint")} />
              {label}
              {count > 0 ? (
                <span className="mono rounded bg-raised px-1 text-[10px] text-faint">{count}</span>
              ) : null}
              {active ? <span className="absolute inset-x-2 -bottom-px h-px bg-accent" /> : null}
            </button>
          );
        })}
      </nav>

      {tab === "overview" ? <OverviewTab project={project} onGoTo={changeTab} /> : null}
      {tab === "request" ? <RequestTab project={project} onChange={setProject} /> : null}
      {tab === "clarification" ? <ClarificationTab project={project} onChange={setProject} /> : null}
      {tab === "responses" ? <ResponsesTab project={project} /> : null}
      {tab === "costs" ? <CostsTab project={project} onChange={setProject} /> : null}
      {tab === "brief" ? <BriefTab project={project} onChange={setProject} /> : null}
    </div>
  );
}

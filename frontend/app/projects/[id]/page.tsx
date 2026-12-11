"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { useParams, useSearchParams } from "next/navigation";
import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowLeft,
  ClipboardList,
  Coins,
  FileText,
  History,
  LayoutPanelTop,
  MessagesSquare,
  RefreshCw,
  Pencil,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import {
  Badge,
  Button,
  Card,
  Skeleton,
  Input,
} from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
const OverviewTab = dynamic(() => import("@/components/tabs/overview").then(m => m.OverviewTab), { loading: () => <div role="status" className="py-6 text-sm text-muted">Opening section…</div> });
const RequestTab = dynamic(() => import("@/components/tabs/request").then(m => m.RequestTab), { loading: () => <div role="status" className="py-6 text-sm text-muted">Opening section…</div> });
const ClarificationTab = dynamic(() => import("@/components/tabs/clarification").then(m => m.ClarificationTab), { loading: () => <div role="status" className="py-6 text-sm text-muted">Opening section…</div> });
const ResponsesTab = dynamic(() => import("@/components/tabs/responses").then(m => m.ResponsesTab), { loading: () => <div role="status" className="py-6 text-sm text-muted">Opening section…</div> });
const CostsTab = dynamic(() => import("@/components/tabs/costs").then(m => m.CostsTab), { loading: () => <div role="status" className="py-6 text-sm text-muted">Opening section…</div> });
const BriefTab = dynamic(() => import("@/components/tabs/brief").then(m => m.BriefTab), { loading: () => <div role="status" className="py-6 text-sm text-muted">Opening section…</div> });

const TABS = [
  { id: "overview", label: "Overview", icon: LayoutPanelTop },
  { id: "request", label: "Client Request", icon: ClipboardList },
  { id: "clarification", label: "Clarification", icon: MessagesSquare },
  { id: "responses", label: "Response History", icon: History },
  { id: "costs", label: "Cost Estimation", icon: Coins },
  { id: "brief", label: "Project Brief", icon: FileText },
] as const;

type TabId = (typeof TABS)[number]["id"];

const STATUS: Record<
  string,
  { label: string; tone: "neutral" | "accent" | "warn" }
> = {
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
        project.questions.filter((q) => q.status === "open" && !q.dismissed)
          .length +
        project.conflicts.filter((c) => c.status === "open").length +
        project.scope_changes.filter((c) =>
          ["pending", "later"].includes(c.decision),
        ).length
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
  const [renameOpen, setRenameOpen] = React.useState(false);
  const [name, setName] = React.useState("");
  const [clientName, setClientName] = React.useState("");
  const [renaming, setRenaming] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const requestedTab = searchParams.get("tab");
  const tab: TabId = TABS.some((t) => t.id === requestedTab)
    ? (requestedTab as TabId)
    : "overview";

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
            Projects belong to the anonymous session in this browser. If you
            cleared site data or opened this link elsewhere, the project is not
            reachable.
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

  const status = STATUS[project.status] ?? {
    label: project.status,
    tone: "neutral" as const,
  };

  return (
    <div className="page-enter mx-auto w-full max-w-[1440px] px-4 pb-16 pt-5 sm:px-6 lg:px-10">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 max-w-full flex-1">
          <div className="flex items-center gap-1.5 text-[11px] text-faint">
            <Link href="/projects" className="hover:text-muted">
              Projects
            </Link>
            <span aria-hidden>/</span>
            <span className="mono truncate">{project.id.slice(0, 8)}</span>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="min-w-0 max-w-full break-words text-[24px] font-semibold tracking-tight sm:text-[28px]">
              {project.name}
            </h1>
            <Button
              size="icon"
              variant="ghost"
              aria-label="Rename project"
              onClick={() => {
                setName(project.name);
                setClientName(project.client_name);
                setRenameOpen(true);
              }}
            >
              <Pencil className="h-4 w-4" />
            </Button>
            <Badge tone={status.tone}>{status.label}</Badge>
            {project.brief?.stale ? (
              <Badge tone="warn">Brief out of date</Badge>
            ) : null}
          </div>
          <p className="mt-1 text-[12px] text-faint">
            {project.client_name || "No client name"} ·{" "}
            {project.request.versions > 0
              ? `${project.request.versions} request version${project.request.versions > 1 ? "s" : ""}`
              : "No request yet"}{" "}
            · {project.responses.length} client response
            {project.responses.length === 1 ? "" : "s"}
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

      <label className="mb-5 block text-xs font-medium text-muted sm:hidden">
        Project section
        <select
          aria-label="Project section"
          value={tab}
          onChange={(event) => changeTab(event.target.value as TabId)}
          className="mt-2 h-12 w-full rounded-xl border border-line bg-white px-3 text-base text-ink"
        >
          {TABS.map(({ id, label }) => {
            const count = badgeCount(id, project);
            return <option key={id} value={id}>{label}{count ? ` (${count})` : ""}</option>;
          })}
        </select>
      </label>
      <nav
        className="mb-7 hidden grid-cols-3 gap-1 rounded-2xl border border-line bg-white p-1.5 sm:grid xl:flex"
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
                "relative flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-3 text-[13px] transition-colors",
                active
                  ? "text-info font-medium"
                  : "text-muted hover:bg-raised/50 hover:text-ink",
              )}
            >
              {active && (
                <motion.span
                  layoutId="project-tab-indicator"
                  className="absolute inset-0 rounded-xl bg-[#e8edfd]"
                />
              )}
              <Icon
                className={cn(
                  "relative h-3.5 w-3.5",
                  active ? "text-accent" : "text-faint",
                )}
              />
              <span className="relative">{label}</span>
              {count > 0 ? (
                <span className="relative mono rounded bg-raised px-1 text-[10px] text-faint">
                  {count}
                </span>
              ) : null}
            </button>
          );
        })}
      </nav>

      <Dialog open={renameOpen} onOpenChange={setRenameOpen}>
        <DialogContent
          title="Project details"
          description="Choose a recognizable name for this project."
        >
          <form
            className="space-y-4"
            onSubmit={async (e) => {
              e.preventDefault();
              setRenaming(true);
              try {
                setProject(
                  await api.updateProject(id, {
                    name: name.trim(),
                    client_name: clientName.trim(),
                  }),
                );
                setRenameOpen(false);
                window.dispatchEvent(new Event("briefready:projects-changed"));
                push({ title: "Project details saved", tone: "success" });
              } catch (e) {
                push({
                  title: "Could not save project",
                  description: e instanceof Error ? e.message : "",
                  tone: "error",
                });
              } finally {
                setRenaming(false);
              }
            }}
          >
            <label className="block text-sm">
              Project name
              <Input
                className="mt-1"
                autoFocus
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={200}
              />
            </label>
            <label className="block text-sm">
              Client name
              <Input
                className="mt-1"
                value={clientName}
                onChange={(e) => setClientName(e.target.value)}
                maxLength={200}
              />
            </label>
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="ghost"
                onClick={() => setRenameOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="primary"
                loading={renaming}
                disabled={!name.trim()}
              >
                Save details
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={`${id}-${tab}`}
          initial={{ opacity: 0, y: 7 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.15 }}
        >
          {tab === "overview" ? (
            <OverviewTab project={project} onGoTo={changeTab} />
          ) : null}
          {tab === "request" ? (
            <RequestTab project={project} onChange={setProject} />
          ) : null}
          {tab === "clarification" ? (
            <ClarificationTab project={project} onChange={setProject} />
          ) : null}
          {tab === "responses" ? <ResponsesTab project={project} /> : null}
          {tab === "costs" ? (
            <CostsTab project={project} onChange={setProject} />
          ) : null}
          {tab === "brief" ? (
            <BriefTab project={project} onChange={setProject} />
          ) : null}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

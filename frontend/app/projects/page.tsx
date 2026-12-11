"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";
import { FolderKanban, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { ProjectSummary } from "@/lib/types";
import { cn, compactInr, timeAgo } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Input,
  Progress,
  Skeleton,
} from "@/components/ui/primitives";
import { EmptyState, SearchField } from "@/components/bits";
import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import { useToast } from "@/components/ui/toast";

const STATUS_LABEL: Record<
  string,
  { label: string; tone: "neutral" | "accent" | "warn" }
> = {
  draft: { label: "Draft", tone: "neutral" },
  analyzed: { label: "Analysed", tone: "neutral" },
  clarifying: { label: "Clarifying", tone: "warn" },
  priced: { label: "Estimated", tone: "neutral" },
  approved: { label: "Approved", tone: "accent" },
};

export default function ProjectsPage() {
  const router = useRouter();
  const { push } = useToast();
  const [projects, setProjects] = React.useState<ProjectSummary[] | null>(null);
  const [query, setQuery] = React.useState("");
  const [creating, setCreating] = React.useState(false);
  const [name, setName] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const [deleting, setDeleting] = React.useState<ProjectSummary | null>(null);

  const load = React.useCallback(async (q = "") => {
    const res = await api.listProjects(q);
    setProjects(res.projects);
  }, []);

  React.useEffect(() => {
    load().catch(() => setProjects([]));
  }, [load]);

  React.useEffect(() => {
    const t = window.setTimeout(() => {
      load(query).catch(() => {});
    }, 220);
    return () => window.clearTimeout(t);
  }, [query, load]);

  const create = async () => {
    setCreating(true);
    try {
      const p = await api.createProject({
        name: name.trim() || "Untitled project",
      });
      router.push(`/projects/${p.id}`);
    } catch (e) {
      push({
        title: "Could not create project",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
      setCreating(false);
    }
  };

  const remove = async () => {
    if (!deleting) return;
    try {
      await api.deleteProject(deleting.id);
      push({ title: "Project deleted", tone: "success" });
      setDeleting(null);
      window.dispatchEvent(new Event("briefready:projects-changed"));
      load(query);
    } catch (e) {
      push({
        title: "Could not delete",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    }
  };

  return (
    <div className="page-enter mx-auto w-full max-w-[1440px] px-4 py-8 sm:px-6 lg:px-10">
      <header className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-2xs uppercase tracking-[0.16em] text-faint">
            Workspace
          </p>
          <h1 className="mt-1 text-[32px] font-semibold tracking-tight">
            Your projects
          </h1>
          <p className="mt-2 text-sm text-muted">
            Every request, decision and agreed detail in one place.
          </p>
        </div>
        <div className="flex w-full flex-col items-stretch gap-2 sm:w-auto sm:flex-row sm:items-center">
          <SearchField
            value={query}
            onChange={setQuery}
            placeholder="Search projects"
            className="w-full sm:w-56"
          />
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button variant="primary">
                <Plus className="h-3.5 w-3.5" /> New project
              </Button>
            </DialogTrigger>
            <DialogContent
              title="New project"
              description="Name it now, paste the client request next."
            >
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  create();
                }}
                className="space-y-3"
              >
                <Input
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Lumen Store — e-commerce site"
                  maxLength={200}
                />
                <div className="flex justify-end gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => setOpen(false)}
                  >
                    Cancel
                  </Button>
                  <Button type="submit" variant="primary" loading={creating}>
                    Create project
                  </Button>
                </div>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </header>

      {projects === null ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <Card key={i} className="space-y-3 p-4">
              <Skeleton className="h-3.5 w-2/3" />
              <Skeleton className="h-2.5 w-1/3" />
              <Skeleton className="h-1 w-full" />
            </Card>
          ))}
        </div>
      ) : projects.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title={query ? "No projects match that search" : "No projects yet"}
          description={
            query
              ? "Try a shorter search term, or clear the search to see everything."
              : "Create a project, then paste the message your client actually sent."
          }
          action={
            <Link href="/">
              <Button variant="primary">Paste a client request</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => {
            const status = STATUS_LABEL[p.status] ?? {
              label: p.status,
              tone: "neutral" as const,
            };
            return (
              <Card key={p.id} className="group card-hover flex flex-col p-6">
                <div className="flex items-start justify-between gap-2">
                  <Link href={`/projects/${p.id}`} className="min-w-0 flex-1">
                    <p className="truncate text-[13.5px] font-medium text-ink group-hover:text-accent">
                      {p.name}
                    </p>
                    <p className="mt-0.5 truncate text-[11px] text-faint">
                      {p.client_name || "No client name"} · updated{" "}
                      {timeAgo(p.updated_at)}
                    </p>
                  </Link>
                  <Badge tone={status.tone}>{status.label}</Badge>
                </div>

                <div className="mt-3 grid grid-cols-3 gap-2 border-y border-line/70 py-2.5">
                  <div>
                    <p className="mono text-[13px] text-accent">
                      {p.stats.confirmed_count}
                    </p>
                    <p className="text-[10px] text-faint">confirmed</p>
                  </div>
                  <div>
                    <p className="mono text-[13px] text-warn">
                      {p.stats.unresolved_count}
                    </p>
                    <p className="text-[10px] text-faint">open</p>
                  </div>
                  <div>
                    <p className="mono text-[13px] text-ink">
                      {compactInr(p.stats.estimated_total_paise)}
                    </p>
                    <p className="text-[10px] text-faint">estimate</p>
                  </div>
                </div>

                <div className="mt-3 flex items-center gap-2">
                  <Progress value={p.stats.progress} className="flex-1" />
                  <span className="mono text-[10px] text-faint">
                    {p.stats.progress}%
                  </span>
                  <button
                    onClick={() => setDeleting(p)}
                    className={cn(
                      "rounded p-2 text-faint transition-opacity hover:bg-danger/10 hover:text-danger",
                      "group-hover:opacity-100 focus-visible:opacity-100",
                    )}
                    aria-label={`Delete ${p.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <Dialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)}>
        <DialogContent
          title="Delete this project?"
          description={`“${deleting?.name ?? ""}” and its responses, decisions and approved versions will be removed. This cannot be undone.`}
        >
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={remove}>
              <Trash2 className="h-3.5 w-3.5" /> Delete project
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

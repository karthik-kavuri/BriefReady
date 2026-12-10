"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";
import {
  ArrowUpRight, ChevronRight, CircleDashed, FileText, LayoutDashboard, Plus, SearchX,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ProjectSummary } from "@/lib/types";
import { compactInr, timeAgo } from "@/lib/utils";
import { Badge, Button, Card, Progress, Skeleton } from "@/components/ui/primitives";
import { EmptyState, Metric } from "@/components/bits";
import { PasteBox } from "@/components/paste-box";
import { useToast } from "@/components/ui/toast";

const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  analyzed: "Analysed",
  clarifying: "Clarifying",
  priced: "Estimated",
  approved: "Approved",
};

export default function DashboardPage() {
  const router = useRouter();
  const { push } = useToast();
  const [projects, setProjects] = React.useState<ProjectSummary[] | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [sampleLoading, setSampleLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    try {
      const res = await api.listProjects();
      setProjects(res.projects);
    } catch {
      setProjects([]);
    }
  }, []);

  React.useEffect(() => {
    load();
  }, [load]);

  const analyse = async (text: string) => {
    setLoading(true);
    setError(null);
    try {
      const project = await api.createProject({ request_text: text });
      if (project.diagnostic?.ai_status === "failed") {
        push({
          title: "Analysed with the deterministic engine",
          description: "The AI provider did not respond, so rules-only extraction was used. Nothing is fabricated.",
          tone: "info",
        });
      }
      router.push(`/projects/${project.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not analyse this request");
      setLoading(false);
    }
  };

  const sample = async () => {
    setSampleLoading(true);
    setError(null);
    try {
      const project = await api.createSample();
      router.push(`/projects/${project.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the sample project");
      setSampleLoading(false);
    }
  };

  const totals = React.useMemo(() => {
    const list = projects ?? [];
    return {
      count: list.length,
      confirmed: list.reduce((n, p) => n + p.stats.confirmed_count, 0),
      open: list.reduce((n, p) => n + p.stats.unresolved_count, 0),
      value: list.reduce((n, p) => n + (p.stats.estimated_total_paise ?? 0), 0),
    };
  }, [projects]);

  return (
    <div className="mx-auto w-full max-w-[1180px] px-4 py-6 sm:px-6 lg:px-8">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-2xs uppercase tracking-[0.16em] text-faint">Workspace</p>
          <h1 className="mt-1 text-[22px] font-semibold tracking-tight">Dashboard</h1>
          <p className="mt-1 max-w-xl text-[13px] leading-relaxed text-muted">
            Paste a client request to extract confirmed requirements, spot missing details, and generate an editable brief.
          </p>
        </div>
        <Link href="/projects">
          <Button variant="secondary">
            All projects
            <ChevronRight className="h-3.5 w-3.5" />
          </Button>
        </Link>
      </header>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-4">
          <PasteBox onSubmit={analyse} onSample={sample} loading={loading} sampleLoading={sampleLoading} error={error} autoFocus />

          <section aria-labelledby="recent">
            <div className="mb-2 flex items-center justify-between">
              <h2 id="recent" className="text-[13px] font-medium text-ink">
                Recent projects
              </h2>
              {projects && projects.length > 0 ? (
                <Link href="/projects" className="text-[12px] text-muted hover:text-ink">
                  View all
                </Link>
              ) : null}
            </div>

            {projects === null ? (
              <div className="space-y-2">
                {[0, 1, 2].map((i) => (
                  <Card key={i} className="flex items-center gap-3 p-3.5">
                    <Skeleton className="h-8 w-8 rounded-lg" />
                    <div className="flex-1 space-y-1.5">
                      <Skeleton className="h-3 w-1/3" />
                      <Skeleton className="h-2.5 w-1/4" />
                    </div>
                    <Skeleton className="h-6 w-16" />
                  </Card>
                ))}
              </div>
            ) : projects.length === 0 ? (
              <EmptyState
                icon={SearchX}
                title="No projects yet"
                description="Paste a client request above to create your first brief. Nothing to configure, no account needed."
              />
            ) : (
              <ul className="space-y-2">
                {projects.slice(0, 6).map((p) => (
                  <li key={p.id}>
                    <Link href={`/projects/${p.id}`} className="block">
                      <Card className="card-hover flex items-center gap-3 p-3.5">
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-raised">
                          <FileText className="h-3.5 w-3.5 text-faint" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <p className="truncate text-[13px] font-medium text-ink">{p.name}</p>
                            <Badge tone={p.status === "approved" ? "accent" : p.status === "clarifying" ? "warn" : "neutral"}>
                              {STATUS_LABEL[p.status] ?? p.status}
                            </Badge>
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-faint">
                            <span className="mono">{p.stats.confirmed_count} confirmed</span>
                            <span className="mono">{p.stats.unresolved_count} open</span>
                            <span className="mono">{compactInr(p.stats.estimated_total_paise)}</span>
                            <span>{timeAgo(p.updated_at)}</span>
                          </div>
                        </div>
                        <div className="hidden w-24 shrink-0 sm:block">
                          <Progress value={p.stats.progress} />
                          <p className="mono mt-1 text-right text-[10px] text-faint">{p.stats.progress}%</p>
                        </div>
                        <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-faint" />
                      </Card>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <aside className="space-y-3">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-1">
            <Metric label="Projects" value={projects === null ? "—" : totals.count} hint="Saved in this browser" />
            <Metric
              label="Confirmed requirements"
              value={projects === null ? "—" : totals.confirmed}
              hint="Quoted from request"
              tone="accent"
            />
            <Metric
              label="Open questions"
              value={projects === null ? "—" : totals.open}
              hint="Needs client reply"
              tone="warn"
            />
            <Metric
              label="Estimated scope"
              value={projects === null ? "—" : compactInr(totals.value)}
              hint="Editable estimates"
            />
          </div>

          <Card className="p-4">
            <div className="flex items-center gap-2">
              <LayoutDashboard className="h-3.5 w-3.5 text-faint" />
              <p className="text-[12px] font-medium text-ink">How this works</p>
            </div>
            <ol className="mt-3 space-y-2.5">
              {[
                ["Paste", "Add the original client message."],
                ["Review", "See what is confirmed, unclear, or missing."],
                ["Clarify", "Send questions and paste the client's reply."],
                ["Estimate", "Price features and fit them to the budget."],
                ["Approve", "Save a locked, approved project brief."],
              ].map(([step, text], i) => (
                <li key={step} className="flex gap-2.5">
                  <span className="mono mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border border-line bg-raised text-[9px] text-faint">
                    {i + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="text-[12px] text-ink">{step}</p>
                    <p className="text-[11px] leading-relaxed text-faint">{text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </Card>

          <Card className="p-4">
            <div className="flex items-center gap-2">
              <CircleDashed className="h-3.5 w-3.5 text-faint" />
              <p className="text-[12px] font-medium text-ink">No account needed</p>
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-muted">
              BriefReady opens straight into the product. Your projects live in an anonymous session in this
              browser, so bookmark a project rather than clearing site data.
            </p>
            <Link href="/projects" className="mt-3 inline-flex items-center gap-1 text-[11px] text-accent hover:underline">
              <Plus className="h-3 w-3" /> New project
            </Link>
          </Card>
        </aside>
      </div>
    </div>
  );
}

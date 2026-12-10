"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import * as React from "react";
import {
  ArrowUpRight,
  Check,
  CheckCheck,
  CircleDashed,
  FileText,
  FolderOpen,
  MessageSquare,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ProjectSummary } from "@/lib/types";
import { compactInr, timeAgo } from "@/lib/utils";
import { Badge, Button, Skeleton } from "@/components/ui/primitives";
import { PasteBox } from "@/components/paste-box";
import { useToast } from "@/components/ui/toast";
import { CountUp } from "@/components/workspace-charts";

const ClarityRing = dynamic(
  () => import("@/components/analytics-charts").then((m) => m.ClarityRing),
  {
    ssr: false,
    loading: () => <Skeleton className="h-44 w-full rounded-2xl" />,
  },
);

export default function DashboardPage() {
  const router = useRouter();
  const { push } = useToast();
  const [projects, setProjects] = React.useState<ProjectSummary[] | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [sampleLoading, setSampleLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [loadError, setLoadError] = React.useState(false);
  React.useEffect(() => {
    api
      .listProjects()
      .then((r) => setProjects(r.projects))
      .catch(() => setLoadError(true));
  }, []);

  const analyse = async (text: string) => {
    setLoading(true);
    setError(null);
    try {
      const p = await api.createProject({ request_text: text });
      if (p.diagnostic?.ai_status === "failed")
        push({
          title: "Request reviewed with rules",
          description:
            "The AI service was unavailable. Review the extracted findings before sharing.",
          tone: "info",
        });
      router.push(`/projects/${p.id}?tab=request`);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not analyze this request",
      );
      setLoading(false);
    }
  };
  const sample = async () => {
    setSampleLoading(true);
    setError(null);
    try {
      const p = await api.createSample();
      router.push(`/projects/${p.id}?tab=request`);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not analyze the example",
      );
      setSampleLoading(false);
    }
  };
  const list = projects ?? [];
  const total = (key: keyof ProjectSummary["stats"]) =>
    list.reduce((n, p) => n + (p.stats[key] ?? 0), 0);
  const hasProjects = list.length > 0;
  const answered = total("answered_count");
  const open = total("unresolved_count");
  const next = list.find(
    (p) =>
      p.stats.conflicts_open ||
      p.stats.scope_pending ||
      p.stats.unresolved_count,
  );

  return (
    <div className="dashboard page-enter">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow mb-2">Your workspace, a little clearer</p>
          <h1>
            Good work starts with{" "}
            <span className="text-[#637ed2]">a clear brief.</span>
          </h1>
          <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-muted">
            Turn client messages into an editable project brief. See what’s
            agreed, what’s vague, and what to ask next.
          </p>
        </div>
        {hasProjects && (
          <Link href="/projects">
            <Button variant="outline">
              <FolderOpen className="h-4 w-4" /> All projects
            </Button>
          </Link>
        )}
      </header>

      <div className="bento stagger">
        <div className="bento-panel">
          <PasteBox
            onSubmit={analyse}
            onSample={sample}
            loading={loading}
            sampleLoading={sampleLoading}
            error={error}
          />
        </div>
        <aside className="bento-panel insight-panel">
          <div className="flex items-center gap-2 text-[#5169ac]">
            <Sparkles className="h-4 w-4" />
            <span className="text-xs font-semibold">
              From a message to a plan
            </span>
          </div>
          <div className="document-art" aria-hidden="true">
            <div className="art-paper back" />
            <div className="art-paper">
              <FileText className="h-6 w-6 text-[#7b94d9]" />
              <div className="art-line" />
              <div className="art-line w-3/4" />
              <div className="art-check">
                <Check className="h-3 w-3" /> Clear deliverables
              </div>
              <div className="art-check">
                <Check className="h-3 w-3" /> The right questions
              </div>
            </div>
          </div>
          <h2 className="text-xl font-semibold tracking-tight">
            Less guessing.
            <br />
            More agreement.
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-[#5e6e91]">
            Built for freelancers and small teams. Every finding keeps the
            client’s original words close.
          </p>
        </aside>
      </div>

      {hasProjects && (
        <div className="stat-grid stagger">
          {[
            {
              label: "Projects in progress",
              value: list.length,
              icon: FolderOpen,
            },
            {
              label: "Confirmed requirements",
              value: total("confirmed_count"),
              icon: CheckCheck,
            },
            { label: "Questions to clarify", value: open, icon: MessageSquare },
            {
              label: "Scope decisions pending",
              value: total("scope_pending"),
              icon: CircleDashed,
            },
          ].map(({ label, value, icon: Icon }) => (
            <div key={label} className="stat-tile">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-muted">{label}</p>
                <Icon className="h-4 w-4 text-muted" />
              </div>
              <p className="stat-value mt-3">
                <CountUp value={value} />
              </p>
            </div>
          ))}
        </div>
      )}

      <div className="mt-6 grid items-start gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(280px,1fr)]">
        <section className="bento-panel">
          <div className="flex items-center justify-between px-6 py-5">
            <h2 className="section-heading">Recent projects</h2>
            {hasProjects && (
              <Link href="/projects" className="text-xs font-medium text-info">
                View all projects
              </Link>
            )}
          </div>
          {loadError ? (
            <div role="alert" className="p-6 text-sm text-danger">
              Projects could not be loaded. Refresh to reconnect to your
              workspace.
            </div>
          ) : projects === null ? (
            <div className="space-y-4 p-6">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : !hasProjects ? (
            <div className="flex items-center gap-5 border-t border-line px-6 py-9">
              <div className="project-icon">
                <FolderOpen className="h-6 w-6" />
              </div>
              <div>
                <p className="font-medium">Your first project starts above.</p>
                <p className="mt-1 text-sm leading-relaxed text-muted">
                  Paste a message or try the example. We’ll save the brief here
                  automatically.
                </p>
              </div>
            </div>
          ) : (
            list.slice(0, 5).map((p, i) => (
              <Link
                className="project-row"
                key={p.id}
                href={`/projects/${p.id}`}
              >
                <div
                  className="project-icon"
                  style={{
                    background: ["#e9edfc", "#e7f1ed", "#f5eaf2", "#f8f0e0"][
                      i % 4
                    ],
                  }}
                >
                  <FileText className="h-5 w-5" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold">{p.name}</p>
                  <p className="mt-1 text-xs text-muted">
                    {p.stats.confirmed_count} confirmed ·{" "}
                    {p.stats.unresolved_count} open · {timeAgo(p.updated_at)}
                  </p>
                </div>
                <div className="hidden text-right sm:block">
                  <p className="text-sm font-medium">
                    {compactInr(p.stats.estimated_total_paise)}
                  </p>
                  <Badge tone={p.status === "approved" ? "accent" : "neutral"}>
                    {p.status}
                  </Badge>
                </div>
                <ArrowUpRight className="h-4 w-4 shrink-0 text-faint" />
              </Link>
            ))
          )}
        </section>
        {hasProjects ? (
          <section className="bento-panel p-6">
            <h2 className="section-heading">Clarity at a glance</h2>
            <div className="mt-4">
              <ClarityRing answered={answered} open={open} />
            </div>
            {next && (
              <Link
                href={`/projects/${next.id}?tab=clarification`}
                className="mt-6 block rounded-xl bg-[#f4f0fc] p-4"
              >
                <p className="text-xs font-semibold text-[#77609f]">
                  Recommended next action
                </p>
                <p className="mt-1 text-sm font-medium">
                  {next.stats.conflicts_open
                    ? "Resolve conflicting client answers"
                    : next.stats.scope_pending
                      ? "Review proposed scope changes"
                      : "Send unanswered questions"}
                </p>
                <p className="mt-1 truncate text-xs text-muted">{next.name}</p>
              </Link>
            )}
          </section>
        ) : (
          <section className="bento-panel bg-[#edf3ef] p-6">
            <ShieldCheck className="mb-4 h-7 w-7 text-accent" />
            <h2 className="section-heading">The details stay connected.</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              Your original request, supporting quotes, questions and editable
              brief live in one project.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Badge tone="accent">Confirmed</Badge>
              <Badge tone="warn">Unclear</Badge>
              <Badge tone="danger">Missing</Badge>
            </div>
          </section>
        )}
      </div>
      {hasProjects && (
        <div className="mt-5 grid gap-5 lg:grid-cols-[1fr_1.6fr]">
          <section className="bento-panel p-6">
            <h2 className="section-heading">Decisions to uncover</h2>
            <div className="mt-4 flex gap-8">
              <div>
                <p className="text-3xl font-semibold text-warn">
                  <CountUp value={total("unclear_count")} />
                </p>
                <p className="mt-1 text-sm text-muted">Unclear requirements</p>
              </div>
              <div>
                <p className="text-3xl font-semibold text-danger">
                  <CountUp value={total("missing_count")} />
                </p>
                <p className="mt-1 text-sm text-muted">Missing decisions</p>
              </div>
            </div>
          </section>
          {list.some((p) => p.latest_response) && (
            <section className="bento-panel p-6">
              <h2 className="section-heading">Recent client responses</h2>
              <div className="mt-4 space-y-4 border-l-2 border-[#dce5f4] pl-4">
                {list
                  .filter((p) => p.latest_response)
                  .sort(
                    (a, b) =>
                      Date.parse(b.latest_response!.created_at) -
                      Date.parse(a.latest_response!.created_at),
                  )
                  .slice(0, 3)
                  .map((p) => (
                    <Link
                      key={p.id}
                      href={`/projects/${p.id}?tab=responses`}
                      className="block"
                    >
                      <p className="line-clamp-2 text-sm text-ink">
                        {p.latest_response!.text}
                      </p>
                      <p className="mt-1 text-xs text-muted">
                        {p.name} · {timeAgo(p.latest_response!.created_at)}
                      </p>
                    </Link>
                  ))}
              </div>
            </section>
          )}
        </div>
      )}
      <p className="mt-6 flex items-center gap-2 text-xs text-faint">
        <ShieldCheck className="h-3.5 w-3.5" />
        Saved privately in this browser’s anonymous session. Keep site data to
        retain access.
      </p>
    </div>
  );
}

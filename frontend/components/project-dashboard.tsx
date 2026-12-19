"use client";

import { useRouter } from "next/navigation";
import * as React from "react";
import { FolderKanban, Plus } from "lucide-react";
import { api } from "@/lib/api";
import type { ProjectSummary } from "@/lib/types";
import { BrandLoader } from "@/components/brand-loader";
import { Button, Card } from "@/components/ui/primitives";
import { EmptyState, SearchField } from "@/components/bits";
import { ProjectSummaryCard } from "@/components/project-summary-card";
import { timeAgo } from "@/lib/utils";

const statuses = { draft: "Draft", analyzed: "Analysed", clarifying: "Clarifying", priced: "Estimated", approved: "Approved" };

export function ProjectDashboard() {
  const router = useRouter();
  const [projects, setProjects] = React.useState<ProjectSummary[] | null>(null);
  const [error, setError] = React.useState("");
  const [query, setQuery] = React.useState("");
  const [status, setStatus] = React.useState("");
  const load = React.useCallback(() => {
    setError("");
    api.listProjects().then(({ projects: rows }) => setProjects(rows)).catch((e: Error) => setError(e.message));
  }, []);
  React.useEffect(load, [load]);
  const shown = projects?.filter((project) =>
    (!status || project.status === status) && `${project.name} ${project.client_name} ${project.currency}`.toLowerCase().includes(query.trim().toLowerCase())
  );
  const metrics = [
    { label: "Total projects", value: projects?.length ?? "—" },
    { label: "In progress", value: projects?.filter((project) => project.status !== "approved").length ?? "—" },
    {
      label: "Active project members",
      value: projects?.every((project) => project.collaboration)
        ? projects.reduce((total, project) => total + (project.collaboration?.active_members ?? 0), 0)
        : "—",
    },
  ];

  return (
    <div className="homepage-shell page-enter">
      <section className="homepage-hero">
        <div className="homepage-copy">
          <p className="homepage-kicker">FREELANCER WORKSPACE</p>
          <h1>Manage your projects</h1>
          <p>Review scope, follow up with clients, and track delivery.</p>
          <div className="homepage-actions">
            <Button variant="primary" onClick={() => router.push("/new")}><Plus className="h-4 w-4" /> Create new project</Button>
          </div>
        </div>
      </section>

      <dl className="homepage-metrics" aria-label="Freelancer workspace summary">
        {metrics.map(({ label, value }) => (
          <div className="homepage-metric" key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>

      <section className="homepage-projects" aria-labelledby="your-projects">
        <div className="homepage-projects-heading">
          <div>
            <h2 id="your-projects">Your Projects</h2>
            <p>All projects in this workspace</p>
          </div>
          <div className="homepage-filters">
            <SearchField value={query} onChange={setQuery} placeholder="Search projects..." className="w-full sm:w-52" />
            <select aria-label="Filter projects by status" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All Status</option>
              {Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </div>
        </div>

        {error ? <Card className="homepage-table-empty"><p role="alert" className="text-sm text-danger">{error}</p><Button variant="secondary" onClick={load}>Retry</Button></Card>
        : !shown ? <div className="br-loader-panel"><BrandLoader label="Loading projects…" /></div>
        : shown.length ? <div className="studio-project-grid">
            {shown.map((project) => {
              const collaboration = project.collaboration;
              const attention = collaboration ? [
                [collaboration.pending_answers, "answer", "answers"],
                [collaboration.pending_scope, "scope request", "scope requests"],
                [collaboration.pending_briefs, "brief approval", "brief approvals"],
                [collaboration.pending_reversals, "reversal", "reversals"],
              ].filter(([count]) => Number(count) > 0).map(([count, singular, plural]) => `${count} ${count === 1 ? singular : plural}`).join(" · ") : "";
              return <ProjectSummaryCard key={project.id} href={`/projects/${project.id}`} title={project.name}
                contact={project.client_name || "No client name"} status={statuses[project.status as keyof typeof statuses] ?? project.status}
                tone={project.status === "approved" ? "accent" : "neutral"} progress={project.stats.progress}
                detail={`${project.currency} · Updated ${timeAgo(project.updated_at)}${collaboration ? ` · ${collaboration.active_members} members` : ""}`}
                attention={attention} />;
            })}
          </div>
        : <div className="homepage-table-empty"><EmptyState icon={FolderKanban} title={query || status ? "No matching projects" : "No projects yet"} description={query || status ? "Change your search or status filter." : "Create a project to turn your first client request into a brief."} action={!query && !status ? <Button variant="primary" onClick={() => router.push("/new")}><Plus className="h-4 w-4" /> Create new project</Button> : undefined} /></div>}
      </section>
    </div>
  );
}

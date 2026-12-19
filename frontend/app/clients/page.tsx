"use client";

import Link from "next/link";
import React from "react";
import { Briefcase, Plus } from "lucide-react";
import { BrandLoader } from "@/components/brand-loader";
import { Button, Card } from "@/components/ui/primitives";
import { ProjectSummaryCard } from "@/components/project-summary-card";
import { EmptyState, SearchField } from "@/components/bits";
import { Feedback, useResource } from "@/components/collaboration/shared";

type Connection = { id: string; name: string; freelancer: string; status: string; progress?: number;
  open_questions?: number; shared_brief?: boolean; latest_activity?: string };
const labels: Record<string, string> = { draft: "Draft", analyzed: "Analyzed", clarifying: "Clarifying", priced: "Ready for review", approved: "Approved" };

export default function ClientProjects() {
  const resource = useResource<{ projects: Connection[] }>("/client/projects");
  const [query, setQuery] = React.useState("");
  const [freelancer, setFreelancer] = React.useState("");
  const [access, setAccess] = React.useState("");
  const all = resource.data?.projects ?? [];
  const projects = all.filter(row => row.name.toLowerCase().includes(query.trim().toLowerCase())
    && (!freelancer || row.freelancer === freelancer) && (!access || row.status === access));
  const contacts = [...new Set(all.map(row => row.freelancer))].sort();
  const knownQuestionProjects = all.filter(row => row.open_questions !== undefined).length;
  const openQuestions = all.reduce((total, row) => total + (row.open_questions ?? 0), 0);
  const attentionCount = all.filter(row => row.status === "reconnect").length;
  const metrics = [
    { label: "Connected projects", value: all.length },
    { label: "In motion", value: all.filter(row => row.status !== "approved" && row.status !== "reconnect").length },
    { label: "Open questions", value: !all.length ? 0 : knownQuestionProjects ? openQuestions : "—" },
    { label: "Needs attention", value: attentionCount },
  ];

  return <main id="main" className="homepage-shell page-enter client-homepage-shell">
    <section className="homepage-hero">
      <div className="homepage-copy">
        <p className="homepage-kicker">CLIENT WORKSPACE</p>
        <h1>Manage your shared projects</h1>
        <p>Answer questions, review briefs, and follow delivery.</p>
        <div className="homepage-actions"><Link className="br-solid-link" href="/clients/connect"><Plus className="h-4 w-4" /> Add project</Link></div>
      </div>
    </section>

    <dl className="homepage-metrics client-homepage-metrics" aria-label="Client workspace summary">
      {metrics.map(({ label, value }) => <div className="homepage-metric" key={label}>
        <dt>{label}</dt><dd>{resource.data ? value : "—"}</dd>
      </div>)}
    </dl>

    <section className="homepage-projects" aria-labelledby="shared-projects-heading">
      <div className="homepage-projects-heading">
        <div><h2 id="shared-projects-heading">Your Projects</h2><p>Projects shared with your client account</p></div>
        <div className="homepage-filters">
          <SearchField value={query} onChange={setQuery} placeholder="Search projects..." className="w-full sm:w-52" />
          <select aria-label="Filter projects by freelancer" value={freelancer} onChange={event => setFreelancer(event.target.value)}>
            <option value="">All freelancers</option>{contacts.map(name => <option key={name} value={name}>{name}</option>)}
          </select>
          <select aria-label="Filter projects by access" value={access} onChange={event => setAccess(event.target.value)}>
            <option value="">All access</option><option value="reconnect">Needs reconnection</option>
          </select>
        </div>
      </div>

      <Feedback error={resource.error} busy={!resource.data && !resource.error} />
      {resource.error && <Card className="homepage-table-empty"><Button variant="secondary" onClick={() => void resource.load()}>Retry</Button></Card>}
      {!resource.data && !resource.error && <div className="br-loader-panel"><BrandLoader label="Loading projects…" /></div>}
      {resource.data && projects.length > 0 && <div className="studio-project-grid">
        {projects.map(row => <ProjectSummaryCard key={row.id}
          href={row.status === "reconnect" ? `/clients/connect?reconnect=${row.id}` : `/clients/${row.id}`}
          title={row.name} contact={row.freelancer} progress={row.progress}
          status={row.status === "reconnect" ? "Reconnect" : labels[row.status] ?? row.status}
          tone={row.status === "approved" ? "accent" : row.status === "reconnect" ? "warn" : "neutral"}
          detail={row.latest_activity || (row.shared_brief ? "Project brief available" : undefined)}
          attention={row.open_questions === undefined ? undefined : `${row.open_questions} open ${row.open_questions === 1 ? "question" : "questions"}`} />)}
      </div>}
      {resource.data && !projects.length && <div className="homepage-table-empty"><EmptyState icon={Briefcase}
        title={all.length ? "No matching projects" : "No shared projects yet"}
        description={all.length ? "Change your search or filters." : "Connect a project using the access credentials your freelancer gave you."}
        action={all.length ? <Button variant="secondary" onClick={() => { setQuery(""); setFreelancer(""); setAccess(""); }}>Clear filters</Button>
          : <Link className="br-solid-link" href="/clients/connect"><Plus className="h-4 w-4" /> Add project</Link>} />
      </div>}
    </section>
  </main>;
}

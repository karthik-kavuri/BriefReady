"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { BrandLoader } from "@/components/brand-loader";
import { ClientAnswerHistory, ClientBrief, ClientBriefHistory, ClientOverview, ClientQuestions, ConnectionSettings } from "@/components/collaboration/client-sections";
import { ClientProgress } from "@/components/collaboration/progress";
import { GroupWorkspace } from "@/components/collaboration/group";
import { ReviewPage } from "@/components/collaboration/review-pages";
import { call, Feedback, Panel, SharedProject, useResource } from "@/components/collaboration/shared";

export default function ClientProjectPage() {
  const { id, section = [] } = useParams<{ id: string; section?: string[] }>();
  const root = `/clients/${id}`;
  const api = `/collaboration/client/${id}`;
  const resource = useResource<SharedProject>(`${api}/project`);
  const project = resource.data;
  const tab = section[0] ?? "";
  const notificationSection = tab === "questions" ? "questions"
    : tab === "brief" ? (section.length === 1 ? "brief" : section.length === 2 && section[1] === "history" ? "brief_history" : null)
      : tab === "progress" ? "planner_progress" : null;
  const projectLoaded = Boolean(project);
  const [readError, setReadError] = React.useState("");
  React.useEffect(() => {
    if (!projectLoaded || !notificationSection) return;
    setReadError("");
    void call(`${api}/notifications/read-state`, "POST", {
      section: notificationSection,
    }).catch(error => setReadError(error instanceof Error ? error.message : "Unread status could not be updated."));
  }, [api, notificationSection, projectLoaded]);
  if (!project) return <main id="main">{resource.error
    ? <Panel title="Client project" back="/clients"><Feedback error={resource.error} />
        <Link className="br-solid-link mt-3" target="_blank" rel="noopener" href={`/clients/connect?reconnect=${id}`}>Reconnect project</Link>
      </Panel>
    : <div className="br-loader-view"><BrandLoader label="Loading project…" /></div>}</main>;
  return <main id="main" className="page-enter br-client-project-main mx-auto w-full min-w-0 max-w-[1360px] px-4 pb-12 pt-6 sm:px-7 lg:mx-0 lg:max-w-none lg:px-0 lg:pb-0 lg:pt-0">
    <Feedback error={resource.error || readError} />
    {!tab && <ClientOverview project={project} root={root} />}
    {tab === "questions" && section[1] === "history" && section[2] && project.permissions.includes("answer") &&
      <ClientAnswerHistory api={api} root={root} questionId={section[2]} />}
    {tab === "questions" && !section[1] && project.permissions.includes("answer") &&
      <ClientQuestions project={project} api={api} root={root} refreshProject={resource.load} />}
    {tab === "brief" && project.permissions.includes("brief") && (
      section.length === 1 ? <ClientBrief project={project} api={api} root={root} refresh={resource.load} />
        : section.length === 2 && section[1] === "history" ? <ClientBriefHistory project={project} api={api} root={root} />
          : <Panel title="Section unavailable" back={root} />
    )}
    {tab === "progress" && (project.permissions.includes("progress") || project.permissions.includes("tasks")) && <ClientProgress project={project} />}
    {tab === "settings" && <ConnectionSettings key={id + String(section[1])} project={project} id={id} remove={section[1] === "remove"} />}
    {tab === "group" && (section[1] === "reviews" && section[2]
      ? <ReviewPage api={api} root={`${root}/group`} id={section[2]} owner={false} />
      : <GroupWorkspace api={api} root={`${root}/group`} permissions={project.permissions} owner={false} parts={section.slice(1)} />)}
    {tab && !["questions", "brief", "progress", "settings", "group"].includes(tab) && <Panel title="Section unavailable" back={root} />}
  </main>;
}

"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { api, ApiError } from "@/lib/api";
import type { Project } from "@/lib/types";
import { projectSection, projectSections, type ProjectSection } from "@/components/project-navigation";
import { call, useLiveEvents } from "@/components/collaboration/shared";
import { BrandLoader } from "@/components/brand-loader";
import { CurrencyPicker } from "@/components/currency-picker";
import { Button, Card, Input } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";

const OverviewTab = dynamic(() => import("@/components/tabs/overview").then(m => m.OverviewTab));
const RequestTab = dynamic(() => import("@/components/tabs/request").then(m => m.RequestTab));
const ClarificationTab = dynamic(() => import("@/components/tabs/clarification").then(m => m.ClarificationTab));
const CostsTab = dynamic(() => import("@/components/tabs/costs").then(m => m.CostsTab));
const BriefTab = dynamic(() => import("@/components/tabs/brief").then(m => m.BriefTab));
const PlannerTab = dynamic(() => import("@/components/tabs/planner").then(m => m.PlannerTab));

const statuses = { draft: "Draft", analyzed: "Analysed", clarifying: "Clarifying", priced: "Estimated", approved: "Approved" };

export function ProjectScreen({ section }: { section?: ProjectSection }) {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const requested = searchParams.get("tab");
  const tab = section ?? projectSection(requested);
  const view = searchParams.get("view");
  const briefView = view === "approvals" || requested === "brief_approvals" ? "approvals"
    : view === "history" || requested === "brief_history" ? "history" : "main";
  const notificationSection = tab === "brief" && briefView !== "main" ? `brief_${briefView}`
    : tab === "clarification" ? "questions"
    : tab === "planner" ? "planner_progress"
      : ["brief", "request", "costs"].includes(tab) ? tab : null;
  const { push } = useToast();
  const [project, displayProject] = React.useState<Project | null>(null);
  const readSequence = React.useRef(0);
  const invalidateReads = React.useCallback(() => { readSequence.current++; }, []);
  const setProject = React.useCallback((next: Project) => {
    invalidateReads();
    displayProject(next);
  }, [invalidateReads]);
  const [error, setError] = React.useState("");
  const [operationPollError, setOperationPollError] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const [settingsError, setSettingsError] = React.useState("");
  const [details, setDetails] = React.useState({ name: "", client_name: "", status: "", currency: "INR" });
  const [conversion, setConversion] = React.useState("");
  const [settingsDirty, setSettingsDirty] = React.useState(false);
  const changeTab = (next: ProjectSection | "responses") => {
    const query = next === "responses" ? "tab=clarification&view=history" : `tab=${next}`;
    router.replace(`/projects/${id}?${query}`, { scroll: false });
  };
  const loadedId = React.useRef<string | null>(null);
  const refreshProject = React.useCallback(async (reason: "open" | "live" | "poll") => {
    const sequence = ++readSequence.current;
    try {
      const snapshot = await api.getProject(id);
      if (sequence !== readSequence.current) return;
      loadedId.current = snapshot.id;
      displayProject(snapshot);
      setError("");
      setOperationPollError("");
    } catch (cause) {
      if (sequence !== readSequence.current) return;
      const message = cause instanceof Error ? cause.message : "Could not refresh project.";
      if (reason === "poll") setOperationPollError(message);
      if (loadedId.current !== id || (cause instanceof ApiError && [401, 403, 404].includes(cause.status))) {
        setError(message);
      }
    }
  }, [id]);
  React.useEffect(() => {
    loadedId.current = null;
    setError("");
    void refreshProject("open");
    return invalidateReads;
  }, [refreshProject, tab, invalidateReads]);

  useLiveEvents(`/projects/${id}`, () => { void refreshProject("live"); });

  React.useEffect(() => {
    if (!notificationSection) return;
    void call(`/collaboration/owner/${id}/notifications/read-state`, "POST", {
      section: notificationSection,
    }).catch(error => push({
      title: "Unread status could not be updated",
      description: error instanceof Error ? error.message : "Please reopen the section to retry.",
      tone: "error",
    }));
  }, [id, notificationSection, push]);

  const busy = [project?.operation, project?.analysis_operation, project?.plan_operation]
    .some(operation => ["queued", "running"].includes(operation?.status ?? ""));

  React.useEffect(() => {
    if (!busy) {
      setOperationPollError("");
      return;
    }
    let inFlight = false;
    const interval = window.setInterval(async () => {
      if (inFlight || document.hidden) return;
      inFlight = true;
      try {
        await refreshProject("poll");
      } finally {
        inFlight = false;
      }
    }, 2500);
    return () => window.clearInterval(interval);
  }, [busy, refreshProject]);

  React.useEffect(() => {
    setSettingsDirty(false);
  }, [id, tab]);

  React.useEffect(() => {
    if (tab !== "settings" || !project || settingsDirty) return;
    setDetails({ name: project.name, client_name: project.client_name, status: project.status, currency: project.currency });
  }, [tab, project, settingsDirty]);

  if (error) return (
    <Card className="mx-auto mt-8 max-w-xl space-y-4 p-6">
      <p role="alert">{error}</p>
      <div className="flex items-center gap-4">
        <Button variant="secondary" onClick={() => void refreshProject("open")}>Retry loading project</Button>
        <Link href="/dashboard" className="text-accent">Back to projects</Link>
      </div>
    </Card>
  );
  if (!project || project.id !== id) return <div className="br-loader-view"><BrandLoader label="Loading project…" /></div>;
  const currencyChanged = details.currency !== project.currency;
  const moneyExists = project.budget_paise !== null || project.pricing.some((row) => row.price_paise !== 0)
    || project.scope_changes.some((row) => row.price_impact_paise || row.applied_cost_delta);
  const pendingCollaboration = [
    { label: "answers", count: project.collaboration.pending_answers },
    { label: "scope requests", count: project.collaboration.pending_scope },
    { label: "client approvals", count: project.collaboration.pending_briefs },
    { label: "reversals", count: project.collaboration.pending_reversals },
  ].filter((item) => item.count > 0);
  const pendingCollaborationTotal = pendingCollaboration.reduce((total, item) => total + item.count, 0);
  return (
    <div className="page-enter mx-auto w-full max-w-[1360px] px-4 pb-12 pt-6 sm:px-7 lg:px-10">
      <h1 className="sr-only">{projectSections.find(({ id }) => id === tab)?.label}</h1>
      {busy && <p role="status" className="mb-4 rounded-xl border border-line bg-white p-3 text-sm text-info">
        {project.operation?.message || "Working on the project…"}
        {operationPollError && <span className="block text-muted">Status refresh failed: {operationPollError}. Retrying…</span>}
      </p>}
      {project.operation?.status === "failed" && project.operation.kind !== "generate_plan" && <div role="alert" className="mb-4 rounded-xl border border-line bg-white p-3 text-sm text-danger">
        <p>{project.operation.error}</p>
        {project.operation.id && <Button variant="secondary" className="mt-2" disabled={saving} onClick={async () => {
          setSaving(true);
          try { setProject(await api.retryOperation(id, project.operation!.id!)); }
          catch (error) { push({ title: "Could not retry", description: error instanceof Error ? error.message : "Please retry.", tone: "error" }); }
          finally { setSaving(false); }
        }}>Retry saved operation</Button>}
      </div>}
      {tab === "settings" ? (
        <Card className="max-w-3xl p-5 sm:p-6">
          <form className="space-y-4" onChange={() => setSettingsDirty(true)} onSubmit={async (event) => {
            event.preventDefault();
            setSaving(true);
            setSettingsError("");
            try {
              setProject(await api.updateProject(id, { ...details, conversion_rate: conversion ? Number(conversion) : undefined }));
              setSettingsDirty(false);
              window.dispatchEvent(new Event("briefready:projects-changed"));
              push({ title: "Project settings saved", tone: "success" });
            } catch (e) {
              setSettingsError(e instanceof Error ? e.message : "Settings could not be saved.");
            } finally {
              setSaving(false);
            }
          }}>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-sm">Project name<Input className="mt-1" required maxLength={200} value={details.name} onChange={(e) => setDetails({ ...details, name: e.target.value })} /></label>
              <label className="block text-sm">Client name<Input className="mt-1" maxLength={200} value={details.client_name} onChange={(e) => setDetails({ ...details, client_name: e.target.value })} /></label>
              <label className="block text-sm">Project status<select aria-label="Project status" className="mt-1 h-11 w-full rounded-xl border border-line px-3" value={details.status} onChange={(e) => setDetails({ ...details, status: e.target.value })}>
                {Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select></label>
              <div><p className="mb-1 text-sm">Project currency</p><CurrencyPicker value={details.currency} onChange={(currency) => { setDetails({ ...details, currency }); setConversion(""); }} /></div>
            </div>
            {currencyChanged && moneyExists && <label className="block text-sm">Conversion rate ({details.currency} per {project.currency})
              <Input className="mt-1" required type="number" step="any" min="0.0000000001" value={conversion} onChange={(e) => setConversion(e.target.value)} />
            </label>}
            {settingsError && <p role="alert" className="text-sm text-danger">{settingsError}</p>}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
              <Link className="text-sm text-danger" href={`/projects/${id}/delete`}>Delete project</Link>
              <Button type="submit" variant="primary" loading={saving}>Save settings</Button>
            </div>
          </form>
        </Card>
      ) : (
      <div key={`${id}-${tab}-${project.currency}`}>
        {tab === "overview" && <>
          <section className="br-sheet mb-6 flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between" aria-labelledby="client-collaboration-title">
            <div>
              <h2 id="client-collaboration-title" className="font-semibold tracking-tight text-ink">Client collaboration</h2>
              <p className="mt-1 text-sm text-muted">
                {project.collaboration.active_members} active {project.collaboration.active_members === 1 ? "member" : "members"}
                {" · "}
                {pendingCollaborationTotal
                  ? `${pendingCollaborationTotal} pending ${pendingCollaborationTotal === 1 ? "item" : "items"}`
                  : "All caught up"}
              </p>
              {!!pendingCollaboration.length && <p className="mt-1 text-xs text-muted">
                {pendingCollaboration.map((item) => `${item.count} ${item.label}`).join(" · ")}
              </p>}
            </div>
            <Link className="br-solid-link shrink-0" href={`/projects/${id}/group`}>Open project group →</Link>
          </section>
          <OverviewTab project={project} onGoTo={changeTab} />
        </>}
        {tab === "request" && <RequestTab project={project} onChange={setProject} />}
        {tab === "clarification" && <ClarificationTab project={project} onChange={setProject}
          view={requested === "responses" ? "history" : searchParams.get("view")}
          onView={(view) => router.replace(`/projects/${id}?tab=clarification&view=${view}`, { scroll: false })} />}
        {tab === "costs" && <CostsTab project={project} onChange={setProject} />}
        {tab === "brief" && <BriefTab project={project} onChange={setProject} section={briefView} />}
        {tab === "planner" && <PlannerTab project={project} onChange={setProject} />}
      </div>
      )}
    </div>
  );
}

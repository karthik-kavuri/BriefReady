"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Sparkles } from "lucide-react";
import React from "react";
import { api } from "@/lib/api";
import type { Plan, PlanDeliverable, PlanHistoryItem, PlanPhase, PlanTask, Project, EvidenceSuggestion } from "@/lib/types";
import { Button, Input, Textarea } from "@/components/ui/primitives";
import { Feedback, Panel, useAction, useResource } from "@/components/collaboration/shared";
import { planData, PlannerTab, taskDone } from "@/components/tabs/planner";

import { EvidenceSuggestions } from "@/components/evidence-suggestions";

const asLines = (value: string) => value.split("\n").map(item => item.trim()).filter(Boolean);
const names: Record<string, string> = { title: "Task name", description: "Description", priority: "Priority",
  acceptance_criteria: "Acceptance criteria", dependencies: "Dependencies", steps: "Checklist", phase_id: "Phase",
  source_ids: "Evidence links" };

export function PlanEditor({ projectId, section }: { projectId: string; section: string[] }) {
  const [type, id] = section;
  const resource = useResource<Project>(`/projects/${projectId}`);
  const back = `/projects/${projectId}?tab=planner`;
  const base = `/projects/${projectId}/planner`;
  if (type === "history") return <HistoryPage project={projectId} back={back} revisionId={id} />;
  const project = resource.data;
  if (!project) return <Panel title="Implementation planner" back={back}><Feedback error={resource.error} busy={!resource.error} /></Panel>;
  if (type === "task" && id) return <TaskEditor key={id} project={project} entry={id} back={back} base={base} />;
  if (type === "phase" && id) return <PhaseEditor key={id} project={project} entry={id} back={back} />;
  if (type === "deliverable" && id) return <DeliverableEditor key={id} project={project} entry={id} back={back} />;
  return <Panel title="Implementation planner"><PlannerTab project={project} onChange={() => void resource.load()} /></Panel>;
}

function TaskEditor({ project, entry, back, base }: { project: Project; entry: string; back: string; base: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const plan = planData(project);
  const initial = plan.tasks.find(task => task.id === entry);
  const initialPhase = plan.phases.find(phase => phase.id === params.get("phase") && !phase.archived) ?? plan.phases.find(phase => !phase.archived);
  const [draft, setDraft] = React.useState<PlanTask>(() => initial ?? {
    id: "", title: "", description: "", phase_id: initialPhase?.id ?? "", deliverable_id: plan.deliverables[0]?.id ?? "",
    priority: "medium", dependencies: [], steps: [], source_ids: [], acceptance_criteria: [],
    archived: false, done: false, manual: true, state: "ready",
  });
  const [criteria, setCriteria] = React.useState(draft.acceptance_criteria?.join("\n") ?? "");
  const initialDraft = React.useRef(draft);
  const suggestionId = params.get("suggestion");
  const selected = useResource<EvidenceSuggestion>(suggestionId ? `/projects/${project.id}/suggestions/${suggestionId}` : null);
  const appliedSuggestion = React.useRef("");
  const applySuggestion = React.useCallback((text: string, item: EvidenceSuggestion) => {
    if (!item.task || item.action !== "task") return;
    const task = item.task;
    setDraft(current => ({ ...current,
      title: current.title === initialDraft.current.title ? task.title : current.title,
      description: current.description === initialDraft.current.description ? text : current.description,
      phase_id: current.phase_id === initialDraft.current.phase_id ? task.phase_id : current.phase_id,
      source_ids: [...new Set([...current.source_ids, ...task.source_ids])],
      dependencies: [...new Set([...current.dependencies, ...task.dependencies])],
      steps: [...current.steps, ...task.steps.filter(title => !current.steps.some(step => step.title === title))
        .map(title => ({ id: crypto.randomUUID(), title, done: false }))],
      state: initial ? current.state : "proposed",
    }));
    setCriteria(current => [...new Set([...asLines(current), ...task.acceptance_criteria])].join("\n"));
  }, [initial]);
  React.useEffect(() => {
    const item = selected.data;
    if (!item || appliedSuggestion.current === item.id) return;
    appliedSuggestion.current = item.id;
    applySuggestion(item.edited_text || item.task?.description || item.draft, item);
  }, [selected.data, applySuggestion]);
  const [release, setRelease] = React.useState<string[]>([]);
  const [suggestOpen, setSuggestOpen] = React.useState(false);
  const [confirmArchive, setConfirmArchive] = React.useState(false);
  const protectedFields = initial?.overrides?.filter(field => field !== "deliverable_id") ?? [];
  const proposedFields = Object.entries(initial?.proposed_update ?? {}).filter(([field]) => field !== "deliverable_id");
  const action = useAction();
  if (!initial && entry !== "new") return <Panel title="Task unavailable" back={back} />;
  const submit = (decision?: "accept" | "keep", archive = false) => action.run(async () => {
    if (!draft.title.trim() || !draft.phase_id) {
      action.setError("Enter a task name and select its phase."); return;
    }
    const id = initial?.id ?? crypto.randomUUID();
    const covers = (item: PlanDeliverable) => draft.source_ids.every(source => item.source_ids.includes(source));
    const deliverable = plan.deliverables.find(item => item.id === draft.deliverable_id && covers(item))
      ?? plan.deliverables.find(covers)
      ?? (draft.source_ids.length ? undefined : (plan.deliverables.find(item => item.id === draft.deliverable_id) ?? plan.deliverables[0]));
    if (!deliverable) {
      action.setError(plan.deliverables.length
        ? "The selected evidence links are not part of an existing deliverable. Update Deliverables in the Planner or adjust the evidence links."
        : "Add a deliverable in the Planner before creating a task.");
      return;
    }
    const payload: PlanTask = { ...draft, id, deliverable_id: deliverable.id, title: draft.title.trim(), acceptance_criteria: asLines(criteria),
      steps: draft.steps.filter(step => step.title.trim()), archived: archive || draft.archived };
    await api.editPlan(project.id, {
      ...plan,
      tasks: initial ? plan.tasks.map(task => task.id === initial.id ? payload : task) : [...plan.tasks, payload],
    }, project.plan.revision, release.length ? { [id]: release } : {}, decision ? { [id]: decision } : {});
    window.dispatchEvent(new Event("briefready:projects-changed"));
    router.push(back);
  });
  return <Panel title={initial ? "Edit implementation task" : "Create implementation task"} back={back} intro={project.name}>
    <form className="plan-edit" onSubmit={e => { e.preventDefault(); void submit(); }}>
      <section>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2>Task details</h2>
          <Button type="button" size="sm" variant="ghost" aria-expanded={suggestOpen} onClick={() => setSuggestOpen(value => !value)}>
            <Sparkles className="h-3.5 w-3.5" aria-hidden /> {suggestOpen ? "Hide suggestions" : "Suggest task details"}
          </Button>
        </div>
        {suggestOpen && <EvidenceSuggestions projectId={project.id} surface="planner" targetId={initial?.id} onUse={applySuggestion} />}
        <label>Task name<Input required value={draft.title} maxLength={200} onChange={e => setDraft({ ...draft, title: e.target.value })} /></label>
        <label>Description<Textarea aria-label="Description" rows={4} value={draft.description} maxLength={1500} onChange={e => setDraft({ ...draft, description: e.target.value })} /></label>
        <div className="plan-form-grid">
          <div className="plan-select-field"><label htmlFor="task-phase">Phase</label><select id="task-phase" required value={draft.phase_id} onChange={e => setDraft({ ...draft, phase_id: e.target.value })}>
            <option value="">Select a phase</option>{plan.phases.filter(row => !row.archived || row.id === draft.phase_id).map(row => <option key={row.id} value={row.id}>{row.title}</option>)}</select></div>
          <div className="plan-select-field"><label htmlFor="task-priority">Priority</label><select id="task-priority" value={draft.priority} onChange={e => setDraft({ ...draft, priority: e.target.value as PlanTask["priority"] })}>
            <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></div>
          <div className="plan-select-field"><label htmlFor="task-status">Status</label><select id="task-status" value={draft.state ?? "ready"} onChange={e => setDraft({ ...draft, state: e.target.value as PlanTask["state"] })}>
            <option value="ready">Ready</option><option value="in_progress">In progress</option><option value="blocked">Blocked</option><option value="proposed">Proposed work</option></select></div>
        </div>
        <div className="br-actions">
          {!plan.phases.length && <Link href={`${base}/phase/new`}>Create a phase</Link>}
          <label className="!flex min-h-9 items-center gap-2"><input type="checkbox" checked={taskDone(draft)} onChange={e =>
            setDraft({ ...draft, done: e.target.checked, steps: draft.steps.map(step => ({ ...step, done: e.target.checked })) })} /> Mark task complete</label>
          {draft.archived && <Button type="button" variant="secondary" onClick={() => setDraft({ ...draft, archived: false })}>Restore task</Button>}
        </div>
      </section>
      <section>
        <h2>Acceptance and checklist</h2>
        <label>Acceptance criteria, one per line<Textarea aria-label="Acceptance criteria, one per line" rows={4} value={criteria} onChange={e => setCriteria(e.target.value)} /></label>
        {draft.steps.map((step, i) => <div className="plan-step-edit" key={step.id}>
          <Input aria-label={`Checklist item ${i + 1}`} value={step.title} onChange={e => setDraft({ ...draft, steps: draft.steps.map(row => row.id === step.id ? { ...row, title: e.target.value } : row) })} />
          <Button variant="ghost" type="button" disabled={!i} onClick={() => { const steps = [...draft.steps]; [steps[i - 1], steps[i]] = [steps[i], steps[i - 1]]; setDraft({ ...draft, steps }); }}>Move up</Button>
          <Button variant="ghost" type="button" onClick={() => setDraft({ ...draft, steps: draft.steps.filter(row => row.id !== step.id) })}>Remove</Button>
        </div>)}
        <Button type="button" variant="secondary" disabled={draft.steps.length >= 30} onClick={() => setDraft({ ...draft,
          steps: [...draft.steps, { id: crypto.randomUUID(), title: "", done: false }] })}>Add checklist item</Button>
      </section>
      <section>
        <h2>Evidence and dependencies</h2>
        {Object.entries(project.plan.source_labels).map(([id, label]) => <label className="plan-check" key={id}>
          <input type="checkbox" checked={draft.source_ids.includes(id)} onChange={e => setDraft({ ...draft, source_ids: e.target.checked ? [...draft.source_ids, id] : draft.source_ids.filter(key => key !== id) })} />{label}
          <Link href={`/projects/${project.id}?tab=request&requirement=${id}`}>Open evidence</Link>
        </label>)}
        {initial?.provenance?.filter(item => item.quote).map(item => <blockquote key={item.requirement_id} className="plan-quote">“{item.quote}”</blockquote>)}
        <fieldset><legend>Depends on</legend>{plan.tasks.filter(row => row.id !== initial?.id && !row.archived).map(row => <label className="plan-check" key={row.id}>
          <input type="checkbox" checked={draft.dependencies.includes(row.id)} onChange={e => setDraft({ ...draft, dependencies: e.target.checked ? [...draft.dependencies, row.id] : draft.dependencies.filter(id => id !== row.id) })} />{row.title}
        </label>)}</fieldset>
      </section>
      {(!!protectedFields.length || initial?.review_reason) && <section>
        <h2>Protected changes</h2>
        {initial?.review_reason && <p>{initial.review_reason}</p>}
        {!!proposedFields.length && <dl>{proposedFields.map(([key, value]) => <React.Fragment key={key}>
          <dt>{names[key] ?? key}</dt><dd>{Array.isArray(value) ? value.map(item => typeof item === "string" ? item : "title" in item ? item.title : item.requirement_id).join(", ") : String(value)}</dd>
        </React.Fragment>)}</dl>}
        {protectedFields.map(field => <label className="plan-check" key={field}><input type="checkbox" checked={release.includes(field)}
          onChange={e => setRelease(e.target.checked ? [...release, field] : release.filter(item => item !== field))} />Release protection for {names[field] ?? field}</label>)}
        {initial?.review_reason && <div className="br-actions">
          {!!proposedFields.length && <Button type="button" variant="secondary" onClick={() => submit("accept")}>Accept suggested fields</Button>}
          <Button type="button" variant="secondary" onClick={() => submit("keep")}>Keep my edits</Button>
        </div>}
      </section>}
      <Feedback error={action.error} busy={action.busy} />
      <div className="br-actions"><Link href={back}>Cancel</Link><Button type="submit" variant="primary" disabled={action.busy}>Save task</Button>
        {initial && !initial.archived && <Button type="button" variant="ghost" onClick={() => setConfirmArchive(!confirmArchive)}>Archive task</Button>}
        {confirmArchive && <Button type="button" variant="danger" disabled={action.busy} onClick={() => submit(undefined, true)}>Confirm archive</Button>}</div>
    </form>
  </Panel>;
}

function PhaseEditor({ project, entry, back }: { project: Project; entry: string; back: string }) {
  const router = useRouter();
  const action = useAction();
  const plan = planData(project);
  const phase = plan.phases.find(row => row.id === entry);
  const [title, setTitle] = React.useState(phase?.title ?? "");
  const [archived, setArchived] = React.useState(phase?.archived ?? false);
  const [position, setPosition] = React.useState(phase ? plan.phases.findIndex(row => row.id === phase.id) + 1 : plan.phases.length + 1);
  return <Panel title={`${entry === "new" ? "Add" : "Edit"} phase`} back={back} intro={project.name}>
    <form className="plan-edit" onSubmit={e => { e.preventDefault(); void action.run(async () => {
      const id = entry === "new" ? crypto.randomUUID() : entry;
      const row: PlanPhase = { id, title: title.trim(), archived };
      const phases = plan.phases.filter(item => item.id !== id);
      phases.splice(Math.max(0, position - 1), 0, row);
      await api.editPlan(project.id, { ...plan, phases }, project.plan.revision);
      router.push(back);
    }); }}>
      <section><h2>Phase details</h2>
        <label>Title<Input required maxLength={200} value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label>Position<Input type="number" min={1} max={plan.phases.length + Number(entry === "new")} value={position}
          onChange={e => setPosition(Number(e.target.value))} /></label>
        <label className="plan-check"><input type="checkbox" checked={archived} onChange={e => setArchived(e.target.checked)} />Archive phase and exclude its work from active progress</label>
      </section>
      <Feedback error={action.error} busy={action.busy} /><div className="br-actions"><Link href={back}>Cancel</Link>
        <Button variant="primary" type="submit" disabled={!title.trim() || action.busy}>Save phase</Button></div>
    </form>
  </Panel>;
}

function DeliverableEditor({ project, entry, back }: { project: Project; entry: string; back: string }) {
  const router = useRouter();
  const action = useAction();
  const plan = planData(project);
  const deliverable = plan.deliverables.find(row => row.id === entry);
  const [title, setTitle] = React.useState(deliverable?.title ?? "");
  const [description, setDescription] = React.useState(deliverable?.description ?? "");
  const [criteria, setCriteria] = React.useState((deliverable?.acceptance_criteria ?? []).join("\n"));
  const [sources, setSources] = React.useState<string[]>(deliverable?.source_ids ?? []);
  if (entry !== "new" && !deliverable) return <Panel title="Deliverable unavailable" back={back} />;
  return <Panel title={`${entry === "new" ? "Add" : "Edit"} deliverable`} back={back} intro={project.name}>
    <form className="plan-edit" onSubmit={e => { e.preventDefault(); void action.run(async () => {
      const id = entry === "new" ? crypto.randomUUID() : deliverable!.id;
      const row: PlanDeliverable = {
        id, title: title.trim(), description: description.trim(), acceptance_criteria: asLines(criteria),
        source_ids: sources, accepted: deliverable?.accepted ?? false,
      };
      const deliverables = deliverable
        ? plan.deliverables.map(item => item.id === id ? row : item)
        : [...plan.deliverables, row];
      await api.editPlan(project.id, { ...plan, deliverables }, project.plan.revision);
      window.dispatchEvent(new Event("briefready:projects-changed"));
      router.push(back);
    }); }}>
      <section><h2>Deliverable details</h2>
        <label>Deliverable name<Input required maxLength={200} value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label>Description <span className="text-muted">(optional)</span>
          <Textarea rows={3} maxLength={1200} value={description} onChange={e => setDescription(e.target.value)} /></label>
        <label>Acceptance criteria, one per line<Textarea rows={3} value={criteria} onChange={e => setCriteria(e.target.value)} /></label>
      </section>
      <section><h2>Evidence links</h2>
        {Object.entries(project.plan.source_labels).map(([key, label]) => <label className="plan-check" key={key}>
          <input type="checkbox" checked={sources.includes(key)} onChange={e => setSources(e.target.checked ? [...sources, key] : sources.filter(item => item !== key))} />{label}
          <Link href={`/projects/${project.id}?tab=request&requirement=${key}`}>Open evidence</Link>
        </label>)}
        {!Object.keys(project.plan.source_labels).length && <p className="text-sm text-muted">Confirm project requirements to link evidence.</p>}
      </section>
      <Feedback error={action.error} busy={action.busy} /><div className="br-actions"><Link href={back}>Cancel</Link>
        <Button variant="primary" type="submit" disabled={!title.trim() || action.busy}>Save deliverable</Button></div>
    </form>
  </Panel>;
}

function HistoryPage({ project, back, revisionId }: { project: string; back: string; revisionId?: string }) {
  const path = `/projects/${project}/plan/history`;
  const rows = useResource<PlanHistoryItem[]>(path);
  const currentProject = useResource<Project>(revisionId ? null : `/projects/${project}`);
  const revision = useResource<{ version: number; origin: string; summary?: string; created_at?: string; plan: Plan }>(
    revisionId ? `${path}/${revisionId}` : null);
  const useRevisionAction = useAction();
  const [pendingRevisionId, setPendingRevisionId] = React.useState("");
  const applySavedRevision = (revisionId: string) => {
    const current = currentProject.data;
    if (!current) return;
    void useRevisionAction.run(async () => {
      await api.usePlanRevision(project, revisionId, current.plan.revision);
      setPendingRevisionId("");
      await Promise.all([currentProject.load(), rows.load()]);
    });
  };
  const savedPlan = revision.data?.plan;
  const historyItem = rows.data?.find(row => row.id === revisionId);
  const summary = revision.data?.summary || historyItem?.summary || "Saved plan snapshot";
  const createdAt = revision.data?.created_at || historyItem?.created_at;
  const taskNames = new Map((savedPlan?.tasks ?? []).map(task => [task.id, task.title]));
  return <Panel title={revisionId ? `Revision ${revision.data?.version ?? ""}` : "Plan revision history"}
    back={revisionId ? `/projects/${project}/planner/history` : back}>
    <Feedback error={revisionId ? revision.error : rows.error || currentProject.error || useRevisionAction.error}
      busy={revisionId ? !revision.data && !revision.error
        : (!rows.data && !rows.error) || (!currentProject.data && !currentProject.error)} />
    {!revisionId && rows.data?.length === 0 && <p className="plan-empty">No plan revisions have been recorded.</p>}
    {!revisionId && <div className="plan-directory">{rows.data?.map(row => {
      const isCurrent = currentProject.data?.plan.version === row.version;
      return <div className="plan-history-entry" key={row.id}>
        <Link className="plan-history-entry-title" href={`/projects/${project}/planner/history/${row.id}`}>
          <strong>Revision {row.version} · {row.summary}</strong>
        </Link>
        <span>{row.origin}</span>
        <small>{new Date(row.created_at).toLocaleString()}</small>
        {isCurrent ? <span className="plan-history-current">Current</span> : <Button size="sm" variant="secondary"
          disabled={!currentProject.data || useRevisionAction.busy} onClick={() => setPendingRevisionId(row.id)}>
          Use this revision
        </Button>}
        {pendingRevisionId === row.id && <div className="plan-history-use-confirm">
          <span>Replace the current planner with revision {row.version}? This won’t create another revision.</span>
          <Button size="sm" variant="primary" loading={useRevisionAction.busy} onClick={() => applySavedRevision(row.id)}>
            Use revision
          </Button>
          <Button size="sm" variant="ghost" disabled={useRevisionAction.busy} onClick={() => setPendingRevisionId("")}>
            Cancel
          </Button>
        </div>}
      </div>;
    })}</div>}
    {revision.data && <div className="plan-history-detail">
      <section className="plan-history-summary">
        <p>{summary}</p>
        <div>{createdAt && <span>Saved {new Date(createdAt).toLocaleString()}</span>}
          <span>{revision.data.origin === "generated" ? "Automatically synchronized" :
            revision.data.origin === "manual" ? "Manual update" : "Earlier plan snapshot"}</span></div>
      </section>
      {!savedPlan?.phases.length && <p className="plan-empty">This revision has no phases.</p>}
      {savedPlan?.phases.map((phase, index) => {
        const tasks = savedPlan.tasks.filter(task => task.phase_id === phase.id);
        const completed = tasks.filter(taskDone).length;
        const percentage = tasks.length ? Math.round(completed / tasks.length * 100) : 0;
        return <details className="plan-phase" key={phase.id} open={index === 0}>
          <summary><span><strong>{phase.title}{phase.archived ? " · Archived" : ""}</strong>
            <small>{completed}/{tasks.length} tasks completed</small></span>
            <span className="plan-phase-percentage">{percentage}%</span></summary>
          {!tasks.length && <p className="plan-phase-empty">No tasks in this phase.</p>}
          {tasks.map(task => {
            const state = task.archived ? "archived" : task.review_reason ? "review"
              : taskDone(task) ? "completed" : task.state || "ready";
            const dependencyNames = task.dependencies.map(id => taskNames.get(id) ?? "Earlier task");
            return <article className="plan-history-task" key={task.id}>
              <div className="plan-history-task-heading">
                <h3>{task.title}</h3>
                <span className="plan-status" data-state={state}>{state.replace("_", " ")}</span>
                <span className="plan-priority">{task.priority} priority</span>
              </div>
              {task.description && <p>{task.description}</p>}
              <p className="plan-history-task-source">
                {task.source_ids.length ? `${task.source_ids.length} linked ${task.source_ids.length === 1 ? "requirement" : "requirements"}`
                  : task.manual ? "Manual task" : "No linked requirement"}
              </p>
              {!!dependencyNames.length && <p><strong>Depends on:</strong> {dependencyNames.join(", ")}</p>}
              {!!task.steps.length && <section>
                <h4>Checklist</h4>
                <ul>{task.steps.map(step => <li key={step.id}>
                  <span>{step.done ? "Done" : "Not done"}</span> {step.title}
                  {step.description && <small>{step.description}</small>}
                </li>)}</ul>
              </section>}
              {!!task.acceptance_criteria?.length && <section>
                <h4>Acceptance criteria</h4>
                <ul>{task.acceptance_criteria.map((criterion, index) => <li key={`${task.id}-criterion-${index}`}>{criterion}</li>)}</ul>
              </section>}
            </article>;
          })}
        </details>;
      })}
    </div>}
  </Panel>;
}

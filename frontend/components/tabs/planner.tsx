"use client";

import Link from "next/link";
import React from "react";
import { ArrowDown, ArrowUp, History, Pencil, Plus, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Plan, PlanTask, Project } from "@/lib/types";
import { Button, Input, Progress } from "@/components/ui/primitives";
import { Feedback, useAction } from "@/components/collaboration/shared";

export function taskDone(task: PlanTask) {
  return task.steps.length ? task.steps.every(step => step.done) : task.done;
}

export function planProgress(tasks: PlanTask[]) {
  const leaves = tasks.flatMap(task => task.steps.length ? task.steps.map(step => step.done) : [task.done]);
  const completed = leaves.filter(Boolean).length;
  return { completed, total: leaves.length, percent: leaves.length ? Math.round(completed / leaves.length * 100) : 0 };
}

export function planData(project: Project): Plan {
  const { phases, tasks, deliverables } = project.plan;
  return { phases, tasks, deliverables };
}

export function PlannerTab({ project, onChange }: { project: Project; onChange: (data: Project) => void }) {
  const [search, setSearch] = React.useState("");
  const [filter, setFilter] = React.useState("");
  const [sort, setSort] = React.useState("order");
  const source = React.useRef("");
  const drawer = React.useRef<HTMLDialogElement>(null);
  const [taskId, setTaskId] = React.useState("");
  const action = useAction();
  const plan = planData(project);
  const selectedTask = plan.tasks.find(task => task.id === taskId);
  const selectedPhase = plan.phases.find(phase => phase.id === selectedTask?.phase_id);
  const base = `/projects/${project.id}/planner`;
  const operation = project.plan_operation ?? (project.operation?.kind === "generate_plan" ? project.operation : null);
  const running = operation?.status === "running" || operation?.status === "queued";
  const active = plan.tasks.filter(task => !task.archived && task.state !== "proposed"
    && task.source_ids.every(id => id in project.plan.source_labels) && !plan.phases.find(phase => phase.id === task.phase_id)?.archived);
  const progress = project.plan.progress ?? planProgress(active);
  const completedTasks = active.filter(taskDone).length;
  const status = running ? "Synchronizing" : operation?.status === "failed" && project.plan.stale ? "Needs attention"
    : project.plan.stale ? "Updates pending" : project.plan.version ? "Current" : "Awaiting confirmed scope";
  const save = (next: Plan) => action.run(async () => { onChange(await api.savePlan(project.id, next, project.plan.revision)); });
  const update = (task: PlanTask) => save({ ...plan, tasks: plan.tasks.map(row => row.id === task.id ? task : row) });
  const toggleStep = (task: PlanTask, stepId: string, done: boolean) => {
    const steps = task.steps.map(step => step.id === stepId ? { ...step, done } : step);
    void update({ ...task, steps, done: steps.every(step => step.done) });
  };
  const openTask = (id: string) => {
    action.setError("");
    setTaskId(id);
    drawer.current?.showModal();
  };
  const move = (id: string, to: string) => {
    if (!id || id === to || action.busy) return;
    const tasks = [...plan.tasks];
    const from = tasks.findIndex(row => row.id === id);
    const destination = tasks.findIndex(row => row.id === to);
    if (from < 0 || destination < 0 || tasks[from].phase_id !== tasks[destination].phase_id) return;
    const [item] = tasks.splice(from, 1);
    tasks.splice(destination, 0, item);
    void save({ ...plan, tasks });
  };
  const visible = plan.tasks.filter(task => {
    const matches = !filter || (filter === "completed" && taskDone(task)) || (filter === "review" && !!task.review_reason)
      || (filter === "active" && active.includes(task) && !taskDone(task)) || (filter === "archived" && task.archived);
    return matches && `${task.title} ${task.description}`.toLowerCase().includes(search.trim().toLowerCase());
  });
  const priority = {high: 0, medium: 1, low: 2};
  return <div className="plan-desk">
    <div className="plan-topline">
      <Link className="plan-link" href={`${base}/history`}><History size={16} /> Revision history</Link>
    </div>
    <section className="plan-strip" aria-label="Plan synchronization and progress">
      <div><span className="plan-label">Synchronization</span><strong>{status}</strong>
        <small>{project.plan.generation_at ? `Last successful sync ${new Date(project.plan.generation_at).toLocaleString()}` :
          "Plans synchronize automatically from available project evidence."}
          {project.plan.generation_mode === "evidence_only" && " Unresolved decisions remain unconfirmed."}</small></div>
      <div className="plan-strip-progress"><span className="plan-label">Implementation progress</span><strong>{progress.percent}%</strong>
        <Progress value={progress.percent} /><small>{completedTasks} of {active.length} tasks completed · {progress.completed}/{progress.total} work items</small></div>
      <div><span className="plan-label">Plan revision</span><strong>{project.plan.version || "—"}</strong></div>
    </section>
    <Feedback error={action.error || (operation?.status === "failed" && project.plan.stale ? operation.error : "")}
      busy={action.busy || running} />
      <div className="plan-toolbar">
        <Input aria-label="Search implementation tasks" placeholder="Find a task" value={search} onChange={e => setSearch(e.target.value)} />
        <select aria-label="Filter tasks" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="">All statuses</option><option value="active">Active</option><option value="completed">Completed</option><option value="review">Needs review</option><option value="archived">Archived</option>
        </select>
        <select aria-label="Sort tasks" value={sort} onChange={e => setSort(e.target.value)}>
          <option value="order">Plan order</option><option value="priority">Priority</option><option value="title">Task name</option>
        </select>
        <Link className="br-solid-link" href={`${base}/phase/new`}><Plus size={16} /> Add phase</Link>
      </div>
      {!plan.phases.length && <section className="plan-empty"><h3>No implementation phases yet</h3><p>Confirm project scope for an evidence-linked plan, or add a phase to start manually.</p></section>}
      {!!project.plan.pending_decisions?.length && <details className="plan-pending"><summary>{project.plan.pending_decisions.length} unanswered client questions</summary>
        <ul>{project.plan.pending_decisions.map(row => <li key={row.id}><Link href={`/projects/${project.id}?tab=clarification`}>{row.title}</Link></li>)}</ul></details>}
      {plan.phases.map((phase, index) => {
        let tasks = visible.filter(task => task.phase_id === phase.id);
        if (sort === "title") tasks = tasks.sort((a, b) => a.title.localeCompare(b.title));
        if (sort === "priority") tasks = tasks.sort((a, b) => priority[a.priority] - priority[b.priority]);
        const tally = planProgress(active.filter(task => task.phase_id === phase.id));
        return <details key={phase.id} className="plan-phase" open={!phase.archived && (index < 2 || !!search || !!filter)}>
          <summary><span><strong>{phase.title}</strong><small>{phase.archived ? "Archived phase" : `${tally.completed}/${tally.total} completed`}</small></span>
            <span className="plan-phase-percentage">{tally.percent}%</span></summary>
          <div className="plan-phase-actions"><Link href={`${base}/phase/${phase.id}`}>Edit phase</Link>
            {!phase.archived && <Link href={`${base}/task/new?phase=${phase.id}`}><Plus size={15} /> Add task</Link>}</div>
          {!!tasks.length && <div className="plan-row-heading" aria-hidden="true"><span>Task / checklist</span><span>Status</span><span>Priority</span><span>Evidence</span></div>}
          {tasks.map((task, position) => <article className="plan-task" key={task.id}
            onDragOver={e => { if (sort === "order") e.preventDefault(); }}
            onDrop={e => { e.preventDefault(); move(source.current, task.id); source.current = ""; }}>
            <div className="plan-task-title">
              <input type="checkbox" aria-label={`Complete ${task.title}`} disabled={action.busy || task.archived || phase.archived || task.state === "proposed"}
                checked={taskDone(task)} onChange={e => update({ ...task, done: e.target.checked,
                  steps: task.steps.map(step => ({ ...step, done: e.target.checked })) })} />
              <button type="button" className="studio-task-title" aria-haspopup="dialog" draggable={sort === "order"}
                onDragStart={e => { source.current = task.id; e.dataTransfer.setData("text/plain", task.id); }}
                onDragEnd={() => { source.current = ""; }}
                onClick={() => openTask(task.id)}>{task.title}</button>
            </div>
            <span className="plan-status" data-state={task.archived ? "archived" : task.review_reason ? "review" : taskDone(task) ? "completed" : task.state || "ready"}>
              {task.archived ? "Archived" : task.review_reason ? "Review needed" : taskDone(task) ? "Completed" : task.state?.replace("_", " ") || "Ready"}
            </span>
            <span className="plan-priority">{task.priority}</span>
            <span className="plan-source">
              {task.source_ids[0] ? <Link href={`/projects/${project.id}?tab=request&requirement=${task.source_ids[0]}`}>{task.source_ids.length} {task.source_ids.length === 1 ? "requirement" : "requirements"}</Link>
                : <span>Manual work</span>}
            </span>
            {!!task.steps.length && <details className="plan-checklist"><summary>{task.steps.filter(step => step.done).length}/{task.steps.length} checklist items</summary>
              {task.steps.map(step => <label key={step.id}><input aria-label={step.title} type="checkbox" checked={step.done} disabled={action.busy || task.archived || phase.archived || task.state === "proposed"}
                onChange={e => toggleStep(task, step.id, e.target.checked)} />{step.title}</label>)}
            </details>}
            {sort === "order" && <div className="plan-reorder">
              <button type="button" aria-label={`Move ${task.title} up`} disabled={!position || action.busy} onClick={() => move(task.id, tasks[position - 1].id)}><ArrowUp size={14} /></button>
              <button type="button" aria-label={`Move ${task.title} down`} disabled={position === tasks.length - 1 || action.busy} onClick={() => move(task.id, tasks[position + 1].id)}><ArrowDown size={14} /></button>
            </div>}
          </article>)}
          {!tasks.length && <p className="plan-phase-empty">No matching tasks.</p>}
        </details>;
      })}
    <dialog ref={drawer} className="studio-task-drawer" aria-labelledby="studio-task-drawer-title"
      onClose={() => setTaskId("")}>
      <header>
        <h2 id="studio-task-drawer-title">Task details</h2>
        <Button type="button" variant="ghost" size="icon" aria-label="Close task details" autoFocus
          onClick={() => drawer.current?.close()}><X size={18} /></Button>
      </header>
      {selectedTask ? (
        <div className="studio-drawer-body">
          {selectedPhase && <p className="studio-drawer-phase">{selectedPhase.title}</p>}
          <h3>{selectedTask.title}</h3>
          <p className="studio-drawer-description">{selectedTask.description}</p>
          {selectedTask.review_reason && <p className="studio-drawer-review">{selectedTask.review_reason}</p>}
          <Feedback error={action.error} busy={action.busy} />
          {selectedTask.steps.length > 0 && <section>
            <h4>Checklist</h4>
            {selectedTask.steps.map(step => <label className="studio-drawer-check" key={step.id}>
              <input type="checkbox" checked={step.done}
                disabled={action.busy || selectedTask.archived || selectedPhase?.archived || selectedTask.state === "proposed"}
                onChange={event => toggleStep(selectedTask, step.id, event.target.checked)} />
              <span>{step.title}{step.description && <small>{step.description}</small>}</span>
            </label>)}
          </section>}
          {!!selectedTask.acceptance_criteria?.length && <section>
            <h4>Acceptance criteria</h4>
            <ul>{selectedTask.acceptance_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul>
          </section>}
          {!!selectedTask.source_ids.length && <section>
            <h4>Linked requirements</h4>
            {selectedTask.source_ids.map(id => {
              const quote = selectedTask.provenance?.find(item => item.requirement_id === id)?.quote;
              return <div className="studio-drawer-evidence" key={id}>
                {project.plan.source_labels[id] ? <Link href={`/projects/${project.id}?tab=request&requirement=${id}`} onClick={() => drawer.current?.close()}>
                  {project.plan.source_labels[id]}
                </Link> : <span>Previous requirement</span>}
                {quote && <blockquote>{quote}</blockquote>}
              </div>;
            })}
          </section>}
          <Link className="br-solid-link" href={`${base}/task/${selectedTask.id}`}><Pencil size={15} /> Edit task</Link>
        </div>
      ) : <p className="studio-drawer-body">This task is no longer available.</p>}
    </dialog>
  </div>;
}

"use client";

import React from "react";
import { Input, Progress } from "@/components/ui/primitives";
import { Panel } from "./shared";
import type { SharedProgressTask, SharedProject } from "./shared";

const taskDone = (task: SharedProgressTask) =>
  task.steps?.length ? task.steps.every((step) => step.done) : !!task.done;

const taskState = (task: SharedProgressTask) =>
  taskDone(task) ? "completed" : task.state || task.status || "ready";

const taskStatus = (task: SharedProgressTask) => {
  if (taskDone(task)) return "Completed";
  const state = task.state || task.status;
  if (state === "blocked") return "Blocked";
  if (state === "in_progress") return "In progress";
  return "Ready";
};

export function ClientProgress({ project }: { project: SharedProject }) {
  const [search, setSearch] = React.useState("");
  const [filter, setFilter] = React.useState("");
  const [sort, setSort] = React.useState("order");
  const plan = project.plan ?? {};
  const phases = plan.phases ?? project.phases ?? [];
  const tasks = plan.tasks ?? project.tasks ?? [];
  const canSeeTasks = project.permissions.includes("tasks");
  const detail = plan.progress ?? project.progress_detail ?? {
    completed: 0,
    total: 0,
    percent: project.progress ?? 0,
  };
  const percent = Math.min(100, Math.max(0, detail.percent ?? project.progress ?? 0));
  const version = plan.version ?? project.plan_version ?? 0;
  const stale = plan.stale ?? project.plan_stale ?? false;
  const generationAt = plan.generation_at ?? project.plan_generation_at;
  const status = stale ? "Updates pending" : version ? "Current" : "Awaiting confirmed scope";
  const priority: Record<string, number> = { high: 0, medium: 1, low: 2 };

  const filteredTasks = tasks.filter((task) => {
    const matches = !filter || (filter === "completed" && taskDone(task))
      || (filter === "active" && !taskDone(task));
    return matches && `${task.title} ${task.description ?? ""}`
      .toLowerCase()
      .includes(search.trim().toLowerCase());
  });

  return <Panel title="Project progress" intro="Follow the work your freelancer has shared with you.">
    <div className="plan-desk">
      <section className="plan-strip" aria-label="Plan synchronization and progress">
        <div>
          <span className="plan-label">Synchronization</span>
          <strong>{status}</strong>
          <small>{generationAt
            ? `Last successful sync ${new Date(generationAt).toLocaleString()}`
            : "Plans update after confirmed project changes."}</small>
        </div>
        <div className="plan-strip-progress">
          <span className="plan-label">Implementation progress</span>
          <strong>{percent}%</strong>
          <Progress value={percent} />
          <small>{canSeeTasks && tasks.length
            ? `${tasks.filter(taskDone).length} of ${tasks.length} tasks completed · ${detail.completed}/${detail.total} work items`
            : `${detail.completed}/${detail.total} work items`}</small>
        </div>
        <div>
          <span className="plan-label">Plan revision</span>
          <strong>{version || "—"}</strong>
          <small>Read-only view of the freelancer’s plan.</small>
        </div>
      </section>

      <div className="plan-toolbar">
        <Input
          aria-label="Search implementation tasks"
          placeholder="Find a task"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          disabled={!canSeeTasks}
        />
        <select
          aria-label="Filter tasks"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          disabled={!canSeeTasks}
        >
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="completed">Completed</option>
        </select>
        <select
          aria-label="Sort tasks"
          value={sort}
          onChange={(event) => setSort(event.target.value)}
          disabled={!canSeeTasks}
        >
          <option value="order">Plan order</option>
          <option value="priority">Priority</option>
          <option value="title">Task name</option>
        </select>
      </div>

      {!phases.length && <section className="plan-empty">
        <h3>No implementation phases yet</h3>
        <p>Progress and phases will appear here once the freelancer confirms the plan.</p>
      </section>}

      {phases.map((phase, index) => {
        let phaseTasks = filteredTasks.filter((task) => task.phase_id === phase.id);
        if (sort === "title") phaseTasks = [...phaseTasks].sort((a, b) => a.title.localeCompare(b.title));
        if (sort === "priority") {
          phaseTasks = [...phaseTasks].sort((a, b) =>
            (priority[a.priority ?? "medium"] ?? 1) - (priority[b.priority ?? "medium"] ?? 1));
        }
        return <details
          key={phase.id}
          className="plan-phase"
          open={index < 2 || !!search || !!filter}
        >
          <summary>
            <span>
              <strong>{phase.title}</strong>
              <small>{phase.archived ? "Archived phase" : `${phase.progress}% complete`}</small>
            </span>
            <span className="plan-phase-percentage">{phase.progress}%</span>
          </summary>
          <div className="px-3 py-2">
            <Progress value={phase.progress} />
          </div>
          {canSeeTasks && !!phaseTasks.length && (
            <div className="plan-row-heading" aria-hidden="true">
              <span>Task / checklist</span>
              <span>Status</span>
              <span>Priority</span>
              <span>Source</span>
            </div>
          )}
          {canSeeTasks && phaseTasks.map((task) => (
            <article className="plan-task" key={task.id}>
              <div className="plan-task-title">
                <input
                  type="checkbox"
                  aria-label={`${task.title} completed`}
                  checked={taskDone(task)}
                  disabled
                  readOnly
                />
                <span className="font-semibold text-[#273b60]">{task.title}</span>
              </div>
              <span className="plan-status" data-state={taskState(task)}>
                {taskStatus(task)}
              </span>
              <span className="plan-priority">{task.priority ?? "medium"}</span>
              <span className="plan-source">
                {task.source_ids?.length ? "Confirmed scope" : "Manual work"}
              </span>
              {!!task.steps?.length && (
                <details className="plan-checklist">
                  <summary>
                    {task.steps.filter((step) => step.done).length}/{task.steps.length} checklist items
                  </summary>
                  {task.steps.map((step) => (
                    <label key={step.id}>
                      <input
                        aria-label={step.title}
                        type="checkbox"
                        checked={step.done}
                        disabled
                        readOnly
                      />
                      {step.title}
                    </label>
                  ))}
                </details>
              )}
            </article>
          ))}
          {canSeeTasks && !phaseTasks.length && (
            <p className="plan-phase-empty">No matching tasks.</p>
          )}
          {!canSeeTasks && (
            <p className="plan-phase-empty">Detailed tasks are not included in your access.</p>
          )}
        </details>;
      })}

    </div>
  </Panel>;
}

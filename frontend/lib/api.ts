import type {
  AnswerSuggestion,
  OptimizeResult,
  Project,
  Plan,
  ProjectSummary,
  Question,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

// The shell and the active page can ask for the same snapshot in one render.
// Share that read only until the next microtask. Later refreshes always fetch anew.
const projectReads = new Map<string, Promise<unknown>>();

export function request<T>(path: string, init?: RequestInit): Promise<T> {
  const projectSnapshot = /^\/api\/(projects\/[^/?]+|collaboration\/client\/[^/?]+\/project)$/.test(path);
  if (!projectSnapshot || (init?.method ?? "GET") !== "GET" || init?.signal || init?.headers) {
    return fetchResource<T>(path, init);
  }
  const pending = projectReads.get(path);
  if (pending) return pending as Promise<T>;
  const read = fetchResource<T>(path, init);
  projectReads.set(path, read);
  queueMicrotask(() => projectReads.delete(path));
  return read;
}

async function fetchResource<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  if (res.status === 204) return undefined as T;

  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }

  if (!res.ok) {
    const detail =
      typeof body === "object" && body && "detail" in body
        ? Array.isArray((body as { detail: unknown }).detail)
          ? ((body as { detail: { msg: string }[] }).detail[0]?.msg ??
            "Request failed")
          : String((body as { detail: unknown }).detail)
        : `Request failed (${res.status})`;
    throw new ApiError(detail, res.status);
  }
  return body as T;
}

const pendingProjectLists = new Map<string, Promise<{ projects: ProjectSummary[] }>>();

export const api = {
  health: () =>
    request<{ status: string; ai_configured: boolean; model: string }>(
      "/api/health",
    ),

  listProjects: (q = "") => {
    const pending = pendingProjectLists.get(q);
    if (pending) return pending;
    const task = request<{ projects: ProjectSummary[] }>(
      `/api/projects${q ? `?q=${encodeURIComponent(q)}` : ""}`,
    ).finally(() => pendingProjectLists.delete(q));
    pendingProjectLists.set(q, task);
    return task;
  },

  getProject: (id: string) => request<Project>(`/api/projects/${id}`),
  retryOperation: (id: string, operation: string) => request<Project>(`/api/projects/${id}/operations/${operation}/retry`, { method: "POST" }),

  createProject: (payload: {
    name?: string;
    client_name?: string;
    request_text?: string;
    currency?: string;
    rate_per_inr?: number;
  }, background = false) =>
    request<Project>(`/api/projects${background ? "?async=true" : ""}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createSample: () =>
    request<Project>("/api/projects/sample", {
      method: "POST",
    }),

  updateProject: (
    id: string,
    payload: {
      name?: string;
      client_name?: string;
      client_budget_inr?: number;
      currency?: string;
      rate_per_inr?: number;
      conversion_rate?: number;
      status?: string;
    },
  ) =>
    request<Project>(`/api/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteProject: (id: string) =>
    request<void>(`/api/projects/${id}`, { method: "DELETE" }),

  generatePlan: (id: string, phase?: string) =>
    request<Project>(`/api/projects/${id}/plan${phase ? `?phase=${encodeURIComponent(phase)}` : ""}`, { method: "POST" }),

  cancelPlanGeneration: (id: string) =>
    request<Project>(`/api/projects/${id}/plan/generation`, { method: "DELETE" }),

  editPlan: (id: string, plan: Plan, revision: string, release = {}, resolve = {}) =>
    request<Project>(`/api/projects/${id}/plan`, {
      method: "PATCH", body: JSON.stringify({ plan, revision, release, resolve }),
    }),

  savePlan: (id: string, plan: Plan, revision: string) =>
    request<Project>(`/api/projects/${id}/plan?revision=${revision}`, { method: "PUT", body: JSON.stringify(plan) }),

  usePlanRevision: (id: string, revisionId: string, revision: string) =>
    request<Project>(`/api/projects/${id}/plan/history/${revisionId}/use?revision=${encodeURIComponent(revision)}`, { method: "POST" }),

  analyzeRequest: (id: string, text: string, background = false) =>
    request<Project>(
      `/api/projects/${id}/request${background ? "?async=true" : ""}`,
      {
        method: "POST",
        body: JSON.stringify({ text }),
      },
    ),

  clearRequest: (projectId: string) =>
    request<Project>(`/api/projects/${projectId}/request`, {
      method: "DELETE",
    }),

  reanalyze: (id: string, background = false) =>
    request<Project>(
      `/api/projects/${id}/reanalyze${background ? "?async=true" : ""}`,
      { method: "POST" },
    ),

  updateRequirement: (id: string, payload: Record<string, unknown>) =>
    request(`/api/requirements/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  addQuestion: (
    projectId: string,
    payload: { text: string; field?: string; priority?: number },
  ) =>
    request(`/api/projects/${projectId}/questions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  suggestAnswer: (projectId: string, questionId?: string) =>
    request<{ items: AnswerSuggestion[] }>(
      `/api/collaboration/owner/${projectId}/suggestions${questionId ? `?question_id=${encodeURIComponent(questionId)}` : ""}`,
    ),

  updateQuestion: (id: string, payload: Record<string, unknown>) =>
    request(`/api/questions/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  shareQuestions: (projectId: string, questionIds: string[], shared = true, memberIds?: string[]) =>
    request<{ questions: Question[] }>(`/api/projects/${projectId}/questions/share`, {
      method: "POST",
      body: JSON.stringify({ question_ids: questionIds, shared, ...(memberIds === undefined ? {} : { member_ids: memberIds }) }),
    }),

  deleteQuestion: (id: string) =>
    request<void>(`/api/questions/${id}`, { method: "DELETE" }),

  addResponse: (projectId: string, text: string, background = false) =>
    request<{
      answered: { code: string; text: string; answer: string }[];
      conflicts: { field: string }[];
      scope_changes: { feature: string; type: string }[];
      new_questions: string[];
      project: Project;
    }>(`/api/projects/${projectId}/responses${background ? "?async=true" : ""}`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),

  resolveConflict: (
    id: string,
    choice: "keep_previous" | "accept_new" | "later",
  ) =>
    request(`/api/conflicts/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ choice }),
    }),

  decideScope: (id: string, decision: "yes" | "no" | "later") =>
    request<{ project: Project }>(`/api/scope-changes/${id}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),

  addPricing: (projectId: string, payload: Record<string, unknown>) =>
    request(`/api/projects/${projectId}/pricing`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updatePricing: (id: string, payload: Record<string, unknown>) =>
    request(`/api/pricing/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deletePricing: (id: string) =>
    request<void>(`/api/pricing/${id}`, { method: "DELETE" }),

  setBudget: (projectId: string, budget_inr: number | null) =>
    request(`/api/projects/${projectId}/budget`, {
      method: "PUT",
      body: JSON.stringify({ budget_inr }),
    }),

  optimize: (projectId: string) =>
    request<OptimizeResult>(`/api/projects/${projectId}/optimize`, {
      method: "POST",
    }),

  applyOptimization: (projectId: string, revision: string) =>
    request<Project>(`/api/projects/${projectId}/optimize/apply`, {
      method: "POST",
      body: JSON.stringify({ revision }),
    }),

  updateBrief: (
    projectId: string,
    sections: Record<string, unknown>,
    edited_fields: string[],
    base_revision?: string,
  ) =>
    request(`/api/projects/${projectId}/brief`, {
      method: "PATCH",
      body: JSON.stringify({ sections, edited_fields, base_revision }),
    }),

  setBriefSharing: (projectId: string, shared: boolean) =>
    request<Project>(`/api/projects/${projectId}/brief/sharing`, {
      method: "PATCH",
      body: JSON.stringify({ shared }),
    }),

  setBriefRevisionSharing: (projectId: string, revisionId: string, shared: boolean) =>
    request<{ item: { id: string; number: number | null; shared: boolean } }>(
      `/api/collaboration/owner/${encodeURIComponent(projectId)}/brief/history/${encodeURIComponent(revisionId)}`,
      { method: "PATCH", body: JSON.stringify({ shared }) },
    ),

  deleteBriefRevision: (projectId: string, revisionId: string) =>
    request<{ id: string; deleted: boolean }>(
      `/api/collaboration/owner/${encodeURIComponent(projectId)}/brief/history/${encodeURIComponent(revisionId)}`,
      { method: "DELETE" },
    ),

  decideBriefSuggestion: (projectId: string, decision: "accept" | "reject") =>
    request(`/api/projects/${projectId}/brief/suggestion/${decision}`, { method: "POST" }),

  refreshBrief: (projectId: string) =>
    request<Project>(`/api/projects/${projectId}/brief/refresh`, { method: "POST" }),

  reviewShare: (projectId: string, kind: "brief" | "checklist" | "questions", text: string, versionId?: string) =>
    request<{ text: string }>(`/api/projects/${projectId}/brief/share-review`, {
      method: "POST",
      body: JSON.stringify({ kind, text, version_id: versionId }),
    }),

  askBrief: (projectId: string, question: string, history: { role: "user" | "assistant"; content: string }[] = []) =>
    request<{
      assessment: "supported" | "partly_supported" | "contradicted" | "not_enough_information";
      answer: string;
      evidence: { reference: string; label: string; content: string }[];
    }>(`/api/projects/${projectId}/brief/ask`, {
      method: "POST",
      body: JSON.stringify({ question, history }),
    }),

  approveBrief: (projectId: string, note: string) =>
    request<{ project: Project }>(`/api/projects/${projectId}/brief/approve`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),

  compareVersions: (projectId: string, versionId: string, against?: string) =>
    request<{
      base: unknown;
      target: unknown;
      diff: {
        added: string[];
        removed: string[];
        changed: { key: string; from: string; to: string }[];
      };
    }>(
      `/api/projects/${projectId}/versions/${versionId}/compare${against ? `?against=${against}` : ""}`,
    ),

  restoreVersion: (projectId: string, versionId: string) =>
    request(`/api/projects/${projectId}/versions/${versionId}/restore`, {
      method: "POST",
    }),

  addDeliverable: (projectId: string, text: string) =>
    request(`/api/projects/${projectId}/deliverables`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),

  updateDeliverable: (id: string, payload: Record<string, unknown>) =>
    request(`/api/deliverables/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteDeliverable: (id: string) =>
    request<void>(`/api/deliverables/${id}`, { method: "DELETE" }),
};

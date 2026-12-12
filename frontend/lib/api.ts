import type {
  Diagnostic,
  OptimizeResult,
  Project,
  ProjectSummary,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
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

  createProject: (payload: {
    name?: string;
    client_name?: string;
    request_text?: string;
  }) =>
    request<Project & { diagnostic?: Diagnostic }>("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createSample: () =>
    request<Project & { diagnostic?: Diagnostic }>("/api/projects/sample", {
      method: "POST",
    }),

  updateProject: (
    id: string,
    payload: {
      name?: string;
      client_name?: string;
      client_budget_inr?: number;
    },
  ) =>
    request<Project>(`/api/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteProject: (id: string) =>
    request<void>(`/api/projects/${id}`, { method: "DELETE" }),

  analyzeRequest: (id: string, text: string) =>
    request<Project & { diagnostic?: Diagnostic }>(
      `/api/projects/${id}/request`,
      {
        method: "POST",
        body: JSON.stringify({ text }),
      },
    ),

  clearRequest: (projectId: string) =>
    request<Project>(`/api/projects/${projectId}/request`, {
      method: "DELETE",
    }),

  reanalyze: (id: string) =>
    request<Project & { diagnostic?: Diagnostic }>(
      `/api/projects/${id}/reanalyze`,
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

  updateQuestion: (id: string, payload: Record<string, unknown>) =>
    request(`/api/questions/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteQuestion: (id: string) =>
    request<void>(`/api/questions/${id}`, { method: "DELETE" }),

  addResponse: (projectId: string, text: string) =>
    request<{
      answered: { code: string; text: string; answer: string }[];
      conflicts: { field: string }[];
      scope_changes: { feature: string; type: string }[];
      new_questions: string[];
      engine: string;
      ai_status: string;
      project: Project;
    }>(`/api/projects/${projectId}/responses`, {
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
  ) =>
    request(`/api/projects/${projectId}/brief`, {
      method: "PATCH",
      body: JSON.stringify({ sections, edited_fields }),
    }),

  refreshBrief: (projectId: string) =>
    request(`/api/projects/${projectId}/brief/refresh`, { method: "POST" }),

  reviewShare: (projectId: string, kind: "brief" | "checklist" | "questions", text: string, versionId?: string) =>
    request<{ text: string }>(`/api/projects/${projectId}/brief/share-review`, {
      method: "POST",
      body: JSON.stringify({ kind, text, version_id: versionId }),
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

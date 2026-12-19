"use client";

import Link from "next/link";
import React from "react";
import { Eye, EyeOff } from "lucide-react";
import { ApiError, request } from "@/lib/api";
import type { Question } from "@/lib/types";
import { Button, Input } from "@/components/ui/primitives";

export function call<T>(path: string, method = "GET", data?: unknown) {
  return request<T>(`/api${path}`, { method, body: data === undefined ? undefined : JSON.stringify(data) });
}

export function broadcastWorkspaceChange() {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel("briefready-workspace");
  channel.postMessage("refresh");
  channel.close();
}

type LiveChannel = { source: EventSource; listeners: Set<() => void> };
const liveChannels = new Map<string, LiveChannel>();

function liveUrl(path: string | null): string | null {
  if (!path) return null;
  const collab = path.match(/^\/collaboration\/(owner|client)\/([^/?#]+)/);
  if (collab) return `/live/collaboration/${collab[1]}/${collab[2]}/events`;
  const project = path.match(/^\/projects\/([^/?#]+)/);
  if (project) return `/live/projects/${project[1]}/events`;
  if (path.startsWith("/client/projects")) return "/live/client/events";
  return null;
}

/** Subscribe to server-pushed change signals for the workspace behind a resource path. */
export function subscribeLive(path: string | null, listener: () => void): () => void {
  const url = liveUrl(path);
  if (!url || typeof window === "undefined" || typeof EventSource === "undefined") return () => {};
  let channel = liveChannels.get(url);
  if (!channel) {
    const source = new EventSource(url, { withCredentials: true });
    const created: LiveChannel = { source, listeners: new Set() };
    source.addEventListener("refresh", () => {
      created.listeners.forEach((notify) => notify());
    });
    // EventSource retries interrupted streams. Refresh once after reconnect
    // to recover changes made while the connection was down.
    let interrupted = false;
    source.onopen = () => {
      if (interrupted) created.listeners.forEach(notify => notify());
      interrupted = false;
    };
    source.onerror = () => {
      interrupted = true;
      if (source.readyState === EventSource.CLOSED && liveChannels.get(url) === created) {
        liveChannels.delete(url);
      }
    };
    liveChannels.set(url, created);
    channel = created;
  }
  channel.listeners.add(listener);
  return () => {
    const current = liveChannels.get(url);
    if (!current || current !== channel) return;
    current.listeners.delete(listener);
    if (!current.listeners.size) {
      current.source.close();
      liveChannels.delete(url);
    }
  };
}

export function useLiveEvents(path: string | null, listener: () => void) {
  const ref = React.useRef(listener);
  ref.current = listener;
  React.useEffect(() => {
    const notify = () => { if (!document.hidden) ref.current(); };
    window.addEventListener("focus", notify);
    const stop = subscribeLive(path, notify);
    return () => {
      stop();
      window.removeEventListener("focus", notify);
    };
  }, [path]);
}

export function useResource<T>(path: string | null) {
  const [snapshot, setSnapshot] = React.useState<{ path: string; data?: T; error?: string }>();
  const generation = React.useMemo(() => ({ path, sequence: 0 }), [path]);
  const load = React.useCallback(async () => {
    const selectedPath = generation.path;
    if (!selectedPath) return;
    const current = ++generation.sequence;
    try {
      const data = await call<T>(selectedPath);
      if (current === generation.sequence) setSnapshot({ path: selectedPath, data });
    } catch (error) {
      if (current !== generation.sequence) return;
      const denied = error instanceof ApiError && [401, 403, 404].includes(error.status);
      setSnapshot(old => ({ path: selectedPath, data: !denied && old?.path === selectedPath ? old.data : undefined, error: message(error) }));
    }
  }, [generation]);
  React.useEffect(() => {
    void load();
    const refresh = () => { if (!document.hidden) void load(); };
    window.addEventListener("focus", refresh);
    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("briefready-workspace");
    channel?.addEventListener("message", refresh);
    const stopLive = subscribeLive(generation.path, refresh);
    return () => {
      ++generation.sequence;
      stopLive();
      window.removeEventListener("focus", refresh);
      channel?.close();
    };
  }, [load, generation]);
  const current = snapshot?.path === path ? snapshot : undefined;
  return { data: current?.data, error: current?.error, load };
}

interface PagedItems<T> {
  items: T[];
  total: number;
  has_more: boolean;
}

export function usePagedItems<T extends { id: string }>(path: string | null, pageSize = 10) {
  const firstPagePath = path
    ? `${path}${path.includes("?") ? "&" : "?"}limit=${pageSize}&offset=0`
    : null;
  const resource = useResource<PagedItems<T>>(firstPagePath);
  const [olderItems, setOlderItems] = React.useState<T[]>([]);
  const [loadingMore, setLoadingMore] = React.useState(false);
  const [olderError, setOlderError] = React.useState("");

  React.useEffect(() => {
    setOlderItems([]);
    setOlderError("");
  }, [path]);

  const items = React.useMemo(() => {
    const seen = new Set<string>();
    return [...(resource.data?.items ?? []), ...olderItems].filter(item => {
      if (seen.has(item.id)) return false;
      seen.add(item.id);
      return true;
    });
  }, [olderItems, resource.data?.items]);
  const total = resource.data?.total ?? resource.data?.items.length ?? 0;

  const loadMore = React.useCallback(async () => {
    if (!path || !resource.data || items.length >= resource.data.total || loadingMore) return;
    setLoadingMore(true);
    setOlderError("");
    try {
      const separator = path.includes("?") ? "&" : "?";
      const page = await call<PagedItems<T>>(
        `${path}${separator}limit=${pageSize}&offset=${items.length}`,
      );
      setOlderItems(current => [...current, ...page.items]);
    } catch (error) {
      setOlderError(message(error));
    } finally {
      setLoadingMore(false);
    }
  }, [items.length, loadingMore, pageSize, path, resource.data]);

  return {
    items,
    total,
    hasMore: items.length < total,
    loading: !resource.data && !resource.error,
    loadingMore,
    loadMore,
    error: resource.error ?? olderError,
    load: resource.load,
  };
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : "The operation could not be completed.";
}

export function Feedback({ error, busy, saved }: { error?: string; busy?: boolean; saved?: string }) {
  if (error) return <p role="alert" className="rounded-lg bg-danger/10 p-3 text-sm text-danger">{error}</p>;
  if (busy || saved) return <p role="status" className="text-sm text-muted">{busy ? "Working…" : saved}</p>;
  return null;
}

export function Panel({ title, back, intro, children }: { title: string; back?: string; intro?: string; children?: React.ReactNode }) {
  return <section className="br-collab-panel">
    {back && <Link href={back} className="br-collab-back">← Back</Link>}
    <header className="mb-7"><h1 className="text-3xl font-semibold tracking-tight text-ink">{title}</h1>
      {intro && <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted">{intro}</p>}</header>
    {children}
  </section>;
}

export function SecretInput({ name, value, onChange, minimum = 1, readOnly = false }: {
  name: string; value: string; onChange?: (value: string) => void; minimum?: number; readOnly?: boolean;
}) {
  const [visible, setVisible] = React.useState(false);
  const id = React.useId();
  return <div className="space-y-1">
    <label htmlFor={id}>{name}</label>
    <div className="flex gap-2">
      <Input id={id} type={visible ? "text" : "password"} value={value} required={!readOnly} readOnly={readOnly}
        minLength={minimum} maxLength={128} autoComplete={readOnly ? "off" : "new-password"}
        onChange={(event) => onChange?.(event.target.value)} />
      <Button type="button" variant="secondary" onClick={() => setVisible(!visible)} aria-label={`${visible ? "Hide" : "Show"} ${name.toLowerCase()}`}>
        {visible ? <EyeOff size={17} /> : <Eye size={17} />}
      </Button>
    </div>
  </div>;
}

export interface Review {
  id: string; actor_id: string; name: string; kind: string; entity_id: string; revision: string;
  body: string; status: string; created_at: string; processing?: boolean; processing_error?: string; stale?: boolean; activity_id?: string;
  details?: { feature?: string; scope_change_id?: string; question?: string };
}

export interface GroupMember { id: string; name: string; role: string; status?: string; permissions: string[]; reauthentication?: boolean; recent_activity?: { id: string; description: string; created_at: string }[] }
export interface SharedProgressTask {
  id: string; title: string; description?: string; phase_id: string; deliverable_id?: string;
  priority?: string; status: string; state?: string; done: boolean; archived?: boolean;
  source_ids?: string[]; steps: { id: string; title: string; done: boolean }[];
}
export interface SharedPhase { id: string; title: string; archived?: boolean; progress: number }
export interface SharedDeliverable {
  id: string; title: string; accepted?: boolean; description?: string;
  acceptance_criteria?: string[]; progress: number;
}
export interface SharedPlan {
  version?: number; revision?: string; stale?: boolean; generation_at?: string | null;
  progress?: { completed: number; total: number; percent: number };
  phases?: SharedPhase[]; deliverables?: SharedDeliverable[]; tasks?: SharedProgressTask[];
}
export interface SharedBriefApproval {
  id?: string; actor_id?: string; name: string; date: string;
}
export interface SharedApprovalSummaryRow {
  id: string; name: string; status: "approved" | "awaiting" | "changes_requested";
  acted_at?: string | null; approval_id?: string | null; request_id?: string | null; request_body?: string;
}
export interface SharedBriefView {
  id: string; revision: string; body: string; current: boolean; number?: number | null;
  document?: import("@tiptap/react").JSONContent | null; published_at?: string;
  unpublished_changes?: boolean; can_approve: boolean; can_request_revision?: boolean;
  approvals: SharedBriefApproval[]; approval_summary?: SharedApprovalSummaryRow[];
  approved_count?: number; required_count: number; fully_approved?: boolean;
  changes_requested_count?: number; my_status?: "approved" | "awaiting" | "changes_requested" | null;
}
export interface SharedProject {
  suggestion_revision?: string;
  name: string; freelancer: string; status: string; currency: string; permissions: string[];
  actor_id: string; revision: string; progress?: number; brief_revision?: string;
  progress_detail?: { completed: number; total: number; percent: number };
  requirements?: { id: string; title: string; value: string; category: string; quote: string }[];
  questions?: Question[];
  phases?: SharedPhase[];
  deliverables?: SharedDeliverable[];
  tasks?: SharedProgressTask[];
  plan?: SharedPlan;
  plan_version?: number; plan_stale?: boolean; plan_generation_at?: string | null;
  brief_shared?: boolean;
  shared_brief?: SharedBriefView | null;
  budget?: { amount: number | null };
  estimates?: { name: string; amount: number; included: boolean }[];
}

export function useAction() {
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try { await action(); broadcastWorkspaceChange(); } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  };
  return { busy, error, run, setError };
}

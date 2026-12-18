"use client";

import React from "react";
import { useParams, useSearchParams } from "next/navigation";
import { Feedback, Panel, useResource } from "@/components/collaboration/shared";
import { Changes, OwnerAnswerHistory, PersonalChangeCard, type Change, type PersonalChange } from "@/components/collaboration/reversals";

type Revision = PersonalChange & {
  original_id: string | null;
  changes?: Change[];
};
export default function HistoryPage() {
  const { id, section = [] } = useParams<{ id: string; section?: string[] }>();
  const root = `/projects/${id}/history`;
  const [rid, action] = section;
  const list = useResource<Revision[]>(rid === "answers" ? null : root);
  if (rid === "answers" && action) return <OwnerAnswerHistory
    api={`/collaboration/owner/${id}`}
    questionId={action}
    back={`/projects/${id}?tab=clarification`}
  />;
  if (!rid) return <HistoryList id={id} root={root} rows={list.data} error={list.error} />;
  if (action === "restore") return <Panel title="Restore a section revision" back={root}>
    <p className="text-sm text-muted">Restore a version from that section’s own history so unrelated project content stays unchanged.</p>
  </Panel>;
  return <RevisionDetail root={root} rid={rid} rows={list.data} error={list.error} />;
}

function HistoryList({ id, root, rows, error }: {
  id: string; root: string; rows?: Revision[]; error?: string;
}) {
  return <Panel title="Version History" back={`/projects/${id}/settings`}
    intro="Every project change is kept in order. Review and compare changes here; restore an item from its own section history.">
    <Feedback error={error} busy={!rows && !error} />
    {rows?.length === 0 && <p className="br-sheet text-sm text-muted">Changes will appear here as project content is updated.</p>}
    <div className="space-y-3">{rows?.map((item, index) => <PersonalChangeCard
      key={item.id}
      change={item}
      titleHref={`${root}/${item.id}`}
      extraActions={index === 0 ? <span className="text-sm text-muted">Current</span> : undefined}
    />)}</div>
  </Panel>;
}

function RevisionDetail({ root, rid, rows, error }: {
  root: string; rid: string; rows?: Revision[]; error?: string;
}) {
  const params = useSearchParams();
  const [compare, setCompare] = React.useState(params.get("compare") || "");
  const detail = useResource<Revision>(`${root}/${rid}?compare=${encodeURIComponent(compare)}`);
  return <Panel title="View changes" back={root}>
    <Feedback error={error || detail.error} busy={!detail.data && !detail.error} />
    {detail.data && <>
      <div className="br-sheet mb-4 space-y-1">
        <h2 className="font-semibold">{detail.data.title}</h2>
        <p className="text-xs text-muted">{detail.data.actor_name} · Revision {detail.data.number} · {new Date(detail.data.created_at).toLocaleString()}</p>
        {detail.data.reason && <p className="text-sm text-muted">{detail.data.reason}</p>}
      </div>
      <label className="mb-4 block text-sm">Compare against
        <select className="ml-3 rounded border border-line p-2" value={compare} onChange={event => setCompare(event.target.value)}>
          <option value="">Previous state</option>
          {rows?.filter(item => item.id !== rid).map(item => <option key={item.id} value={item.id}>Revision {item.number}</option>)}
        </select>
      </label>
      <Changes changes={detail.data.changes || []} />
    </>}
  </Panel>;
}

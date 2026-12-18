"use client";

import Link from "next/link";
import React from "react";
import { Button } from "@/components/ui/primitives";
import { call, Feedback, Panel, Review, useAction, useResource } from "./shared";

export function ReviewPage({ api, root, id, owner }: {
  api: string; root: string; id: string; owner: boolean;
}) {
  const resource = useResource<Review>(`${api}/reviews/${id}`);
  const [confirm, setConfirm] = React.useState(false);
  const action = useAction();
  const row = resource.data;
  const pending = row && ["pending", "later"].includes(row.status);
  const decide = (decision: string) => action.run(async () => {
    await call(`${api}/reviews/${id}/decision`, "POST", { decision, confirmed: confirm });
    await resource.load(); setConfirm(false);
  });
  return <Panel title="Review submission" back={`${root}/${owner ? "activity" : "mine"}`}>
    <Feedback error={resource.error} busy={!row && !resource.error} />
    {row && <div className="space-y-4">
      <div className="br-sheet br-review-summary space-y-2"><p className="text-sm text-muted">{row.name} · <span className="capitalize">{row.kind} · {row.status}</span></p>
        {row.details?.question && <h2 className="font-semibold">{row.details.question}</h2>}
        <p className="whitespace-pre-wrap">{row.body}</p>
        <p className="break-all text-xs text-muted">Revision {row.revision.slice(0, 12)}</p>
        {row.activity_id && <Link className="text-sm text-accent" href={`${root}/activity/${row.activity_id}#activity-${row.activity_id}`}>Open group activity and comments</Link>}
      </div>
      {row.processing && <p role="status" className="br-sheet">Processing this answer and updating the project…</p>}
      {row.processing_error && <p role="alert" className="br-sheet text-danger">{row.processing_error}</p>}
      {owner && pending && <div className="br-sheet space-y-3">
        {row.kind === "scope" && <div className="space-y-2 text-sm"><p>Analyze the request, then approve or decline its scope proposal.</p>
          <Link className="plan-link" href={`${root}/activity`}>Analyze in Group Activity</Link>
          <Link className="plan-link" href={root.replace(/\/group$/, "") + "?tab=clarification&view=history"}>Review scope proposals</Link>
        </div>}
        <label className="flex min-h-10 items-center gap-2"><input type="checkbox" checked={confirm} onChange={e => setConfirm(e.target.checked)} />Confirm the review decision</label>
        <div className="br-actions">
          {row.kind !== "scope" && <Button variant="primary" disabled={!confirm || action.busy || row.processing || row.stale}
            onClick={() => decide("accept")}>Accept submission</Button>}
          <Button variant="secondary" disabled={action.busy} onClick={() => decide("reject")}>Reject</Button>
          <Button variant="ghost" disabled={action.busy} onClick={() => decide("later")}>Review later</Button>
        </div>
      </div>}
      {!owner && pending && row.kind !== "answer" && <Button variant="secondary" disabled={action.busy} onClick={() => decide("withdraw")}>Withdraw submission</Button>}
    </div>}
    <Feedback busy={action.busy} error={action.error} />
  </Panel>;
}

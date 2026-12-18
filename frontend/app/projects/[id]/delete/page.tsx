"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Button } from "@/components/ui/primitives";
import { Feedback, Panel, useAction, useResource } from "@/components/collaboration/shared";
import { api } from "@/lib/api";

export default function DeleteProjectPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const project = useResource<{ name: string }>(`/projects/${id}`);
  const action = useAction();
  const back = `/projects/${id}/settings`;
  return <Panel title="Delete project" back={back}>
    <div className="br-sheet br-form"><p>Deleting {project.data?.name || "this project"} permanently removes project records and access for its stakeholders.</p>
      <Feedback error={project.error || action.error} busy={action.busy} />
      <div className="br-actions"><Link href={back}>Cancel</Link><Button variant="danger" disabled={!project.data || action.busy}
        onClick={() => action.run(async () => { await api.deleteProject(id); router.push("/dashboard"); })}>Delete project</Button></div>
    </div>
  </Panel>;
}

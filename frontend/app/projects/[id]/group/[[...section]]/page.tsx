"use client";

import { useParams, useRouter } from "next/navigation";
import React from "react";
import { GroupWorkspace } from "@/components/collaboration/group";
import { Members } from "@/components/collaboration/members";
import { ReviewPage } from "@/components/collaboration/review-pages";

function BriefRedirect({ id }: { id: string }) {
  const router = useRouter();
  React.useEffect(() => {
    router.replace(`/projects/${id}?tab=brief`);
  }, [id, router]);
  return null;
}

export default function OwnerGroupPage() {
  const { id, section = [] } = useParams<{ id: string; section?: string[] }>();
  const root = `/projects/${id}/group`;
  const api = `/collaboration/owner/${id}`;
  let content: React.ReactNode = null;
  if (section[0] === "members" && section[1]) content = <Members project={id} root={root} parts={section[1] === "manage" ? ["members"] : section} />;
  if (section[0] === "publish") content = <BriefRedirect id={id} />;
  if (section[0] === "reviews" && section[1]) content = <ReviewPage api={api} root={root} id={section[1]} owner />;
  return <GroupWorkspace api={api} root={root} owner parts={section}>{content}</GroupWorkspace>;
}

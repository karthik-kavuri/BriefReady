import { redirect } from "next/navigation";

export default async function LegacyBriefPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/projects/${encodeURIComponent(id)}?tab=brief&view=approvals`);
}

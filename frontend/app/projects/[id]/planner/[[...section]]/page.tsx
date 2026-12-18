"use client";

import { useParams } from "next/navigation";
import { PlanEditor } from "@/components/planner-editor";

export default function DedicatedPlannerPage() {
  const { id, section = [] } = useParams<{ id: string; section?: string[] }>();
  return <PlanEditor projectId={id} section={section} />;
}

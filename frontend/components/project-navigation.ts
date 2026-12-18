import { ClipboardList, Coins, FileText, ListTodo, LayoutPanelTop, MessagesSquare, Settings, Users } from "lucide-react";

export const projectSections = [
  { id: "overview", label: "Overview", icon: LayoutPanelTop },
  { id: "request", label: "Client Request", icon: ClipboardList },
  { id: "clarification", label: "Clarifications", icon: MessagesSquare },
  { id: "brief", label: "Project Brief", icon: FileText },
  { id: "costs", label: "Budget & Costs", icon: Coins },
  { id: "planner", label: "Project Planner", icon: ListTodo },
  { id: "group", label: "Client Collaboration", icon: Users },
  { id: "settings", label: "Project Settings", icon: Settings },
] as const;

export type ProjectSection = (typeof projectSections)[number]["id"];

export function projectSection(value: string | null): ProjectSection {
  if (value === "brief_approvals" || value === "brief_history") return "brief";
  if (value === "responses") return "clarification";
  return projectSections.find((section) => section.id === value)?.id ?? "overview";
}

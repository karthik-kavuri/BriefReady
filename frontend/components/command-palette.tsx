"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  LayoutDashboard,
  FolderOpen,
  Plus,
  Search,
} from "lucide-react";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import type { ProjectSummary } from "@/lib/types";
import { Input } from "@/components/ui/primitives";

export function CommandPalette({
  open,
  onOpenChange,
  projects,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  projects: ProjectSummary[];
}) {
  const router = useRouter();
  const [query, setQuery] = React.useState("");
  const [selected, setSelected] = React.useState(0);
  const actions = [
    {
      label: "Dashboard",
      detail: "Workspace overview",
      href: "/",
      icon: LayoutDashboard,
    },
    {
      label: "All projects",
      detail: "Search and manage projects",
      href: "/projects",
      icon: FolderOpen,
    },
    {
      label: "Analyze a new request",
      detail: "Create a brief from a client message",
      href: "/?new=1",
      icon: Plus,
    },
    ...projects.map((p) => ({
      label: p.name,
      detail: p.client_name || "Project workspace",
      href: `/projects/${p.id}`,
      icon: FileText,
    })),
  ].filter((a) =>
    `${a.label} ${a.detail}`.toLowerCase().includes(query.toLowerCase()),
  );
  React.useEffect(() => {
    setQuery("");
    setSelected(0);
  }, [open]);
  const go = (href: string) => {
    onOpenChange(false);
    router.push(href);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title="Go anywhere"
        description="Search your projects and workspace actions."
        className="!max-w-[580px]"
      >
        <div className="relative">
          <Search className="absolute left-3 top-3 h-4 w-4 text-faint" />
          <Input
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelected(0);
            }}
            placeholder="Search projects or actions…"
            aria-label="Search commands"
            className="h-11 pl-10"
            role="combobox"
            aria-expanded="true"
            aria-controls="command-results"
            aria-activedescendant={
              actions[selected] ? `command-${selected}` : undefined
            }
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setSelected((i) => Math.min(actions.length - 1, i + 1));
              }
              if (e.key === "ArrowUp") {
                e.preventDefault();
                setSelected((i) => Math.max(0, i - 1));
              }
              if (e.key === "Enter" && actions[selected]) {
                e.preventDefault();
                go(actions[selected].href);
              }
            }}
          />
        </div>
        <div
          id="command-results"
          role="listbox"
          className="mt-3 max-h-80 overflow-y-auto"
        >
          {actions.length ? (
            actions.map((a, i) => (
              <button
                id={`command-${i}`}
                key={a.href}
                role="option"
                aria-selected={i === selected}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left ${i === selected ? "bg-[#edf0fc]" : "hover:bg-raised"}`}
                onClick={() => go(a.href)}
              >
                <a.icon className="h-4 w-4 text-info" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">
                    {a.label}
                  </span>
                  <span className="block text-xs text-muted">{a.detail}</span>
                </span>
                {i === selected && (
                  <span className="text-xs text-faint">↵</span>
                )}
              </button>
            ))
          ) : (
            <p className="p-5 text-sm text-muted">
              No matching projects or actions.
            </p>
          )}
        </div>
        <p className="mt-3 border-t border-line pt-3 text-xs text-faint">
          ↑ ↓ to navigate · Enter to open · Esc to close
        </p>
      </DialogContent>
    </Dialog>
  );
}

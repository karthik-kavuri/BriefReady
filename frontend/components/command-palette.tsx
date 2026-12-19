"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import type { LucideIcon } from "lucide-react";
import { Search } from "lucide-react";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/primitives";

export type PaletteItem = {
  id: string;
  label: string;
  detail: string;
  href: string;
  icon: LucideIcon;
};

export function CommandPalette({
  open,
  onOpenChange,
  items,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  items: PaletteItem[];
}) {
  const router = useRouter();
  const [query, setQuery] = React.useState("");
  const [selected, setSelected] = React.useState(0);
  const matches = items.filter((a) =>
    `${a.label} ${a.detail}`.toLowerCase().includes(query.trim().toLowerCase()),
  );
  React.useEffect(() => {
    setQuery("");
    setSelected(0);
  }, [open]);
  React.useEffect(() => {
    setSelected(0);
  }, [query]);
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
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search projects or actions…"
            aria-label="Search commands"
            className="h-11 pl-10"
            role="combobox"
            aria-expanded="true"
            aria-controls="command-results"
            aria-activedescendant={matches[selected] ? `command-${matches[selected].id}` : undefined}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setSelected((i) => Math.min(Math.max(0, matches.length - 1), i + 1));
              }
              if (e.key === "ArrowUp") {
                e.preventDefault();
                setSelected((i) => Math.max(0, i - 1));
              }
              if (e.key === "Enter" && matches[selected]) {
                e.preventDefault();
                go(matches[selected].href);
              }
            }}
          />
        </div>
        <div id="command-results" role="listbox" className="mt-3 max-h-80 overflow-y-auto">
          {matches.length ? (
            matches.map((a, i) => (
              <button
                type="button"
                id={`command-${a.id}`}
                key={`${a.id}-${a.href}`}
                role="option"
                aria-selected={i === selected}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left ${i === selected ? "bg-[#edf0fc]" : "hover:bg-raised"}`}
                onMouseEnter={() => setSelected(i)}
                onClick={() => go(a.href)}
              >
                <a.icon className="h-4 w-4 text-info" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">{a.label}</span>
                  <span className="block truncate text-xs text-muted">{a.detail}</span>
                </span>
                {i === selected && <span className="text-xs text-faint">↵</span>}
              </button>
            ))
          ) : (
            <p className="p-5 text-sm text-muted">No matching projects or actions.</p>
          )}
        </div>
        <p className="mt-3 border-t border-line pt-3 text-xs text-faint">
          ↑ ↓ to navigate · Enter to open · Esc to close
        </p>
      </DialogContent>
    </Dialog>
  );
}

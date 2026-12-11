"use client";

import Link from "next/link";
import dynamic from "next/dynamic";
import Image from "next/image";
import { usePathname } from "next/navigation";
import * as React from "react";
import {
  ChevronsLeft,
  ChevronsRight,
  FolderKanban,
  LayoutDashboard,
  Menu,
  Plus,
  ShieldCheck,
  X,
  Search,
  ChevronRight,
} from "lucide-react";
import { cn, compactInr } from "@/lib/utils";
import { api } from "@/lib/api";
import type { ProjectSummary } from "@/lib/types";
const CommandPalette = dynamic(() => import("@/components/command-palette").then(m => m.CommandPalette), { ssr: false });
import { Button } from "@/components/ui/primitives";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [commandOpen, setCommandOpen] = React.useState(false);
  const [collapsed, setCollapsed] = React.useState(false);
  const [isDesktop, setIsDesktop] = React.useState(false);
  const compact = collapsed && isDesktop;
  const openNavRef = React.useRef<HTMLButtonElement>(null);
  const closeNavRef = React.useRef<HTMLButtonElement>(null);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [recent, setRecent] = React.useState<ProjectSummary[]>([]);

  React.useEffect(() => {
    const media = window.matchMedia("(min-width: 1024px)");
    const update = () => {
      setIsDesktop(media.matches);
      if (media.matches) setMobileOpen(false);
    };
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  React.useEffect(() => {
    if (!mobileOpen || isDesktop) return;
    const previous = document.body.style.overflow;
    const opener = openNavRef.current;
    document.body.style.overflow = "hidden";
    closeNavRef.current?.focus();
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", escape);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", escape);
      opener?.focus();
    };
  }, [mobileOpen, isDesktop]);

  React.useEffect(() => {
    const saved = window.localStorage.getItem("br.sidebar.collapsed");
    if (saved === "1") setCollapsed(true);
  }, []);

  React.useEffect(() => {
    let alive = true;
    const update = () =>
      api
        .listProjects()
        .then((r) => {
          if (alive) setRecent(r.projects);
        })
        .catch(() => {});
    window.addEventListener("briefready:projects-changed", update);
    api
      .listProjects()
      .then((r) => {
        if (alive) setRecent(r.projects);
      })
      .catch(() => {});
    return () => {
      alive = false;
      window.removeEventListener("briefready:projects-changed", update);
    };
  }, [pathname]);

  React.useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  React.useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  const toggle = () => {
    setCollapsed((c) => {
      window.localStorage.setItem("br.sidebar.collapsed", c ? "0" : "1");
      return !c;
    });
  };

  return (
    <div className="flex min-h-dvh bg-bg">
      {/* mobile overlay */}
      {mobileOpen ? (
        <button
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      ) : null}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex shrink-0 flex-col border-r border-line bg-[#fafafc] transition-[width,transform] duration-200",
          compact ? "w-[64px]" : "w-[min(280px,calc(100vw-3rem))] lg:w-[248px]",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
        inert={!isDesktop && !mobileOpen}
        aria-hidden={!isDesktop && !mobileOpen}
        aria-label="Main navigation"
      >
        <div
          className={cn(
            "flex h-[74px] items-center gap-2 border-b border-line px-5",
            compact && "lg:justify-center lg:px-0",
          )}
        >
          <Link
            href="/"
            className="flex items-center gap-2 focus-visible:rounded"
            onClick={() => setMobileOpen(false)}
          >
            <span className={cn("relative block shrink-0 overflow-hidden", compact ? "h-11 w-11" : "h-[57px] w-[172px] lg:h-[69px] lg:w-[208px]")}>
              <Image
                src="/briefready-logo.png"
                alt="BriefReady"
                width={2172}
                height={724}
                priority
                sizes="208px"
                className={cn("max-w-none", compact ? "h-11 w-[132px]" : "h-[57px] w-[172px] lg:h-[69px] lg:w-[208px]")}
              />
            </span>
          </Link>
          <button
            className="ml-auto flex h-11 w-11 shrink-0 items-center justify-center rounded text-faint hover:bg-raised hover:text-ink lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            ref={closeNavRef}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex flex-col gap-1 px-3 py-5" aria-label="Primary">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active =
              href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                onClick={() => setMobileOpen(false)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "group flex h-11 items-center gap-2.5 rounded-lg px-2.5 text-[13px] transition-colors",
                  active
                    ? "bg-[#e7edfc] text-[#4f6cbd] font-medium"
                    : "text-muted hover:bg-raised/60 hover:text-ink",
                  compact && "lg:justify-center lg:px-0",
                )}
                title={label}
              >
                <Icon
                  className={cn(
                    "h-4 w-4 shrink-0",
                    active
                      ? "text-accent"
                      : "text-faint group-hover:text-muted",
                  )}
                />
                {!compact ? <span className="truncate">{label}</span> : null}
              </Link>
            );
          })}
          <Link
            href="/?new=1"
            onClick={() => setMobileOpen(false)}
            className={cn(
              "mt-1 flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted transition-colors hover:bg-raised/60 hover:text-ink",
              compact && "lg:justify-center lg:px-0",
            )}
            title="New project"
          >
            <Plus className="h-4 w-4 shrink-0 text-faint" />
            {!compact ? <span className="truncate">New project</span> : null}
          </Link>
        </nav>

        {!compact && recent.length > 0 ? (
          <div className="mt-2 min-h-0 flex-1 overflow-y-auto px-2 pb-2">
            <p className="px-2.5 pb-1.5 text-xs uppercase tracking-[0.12em] text-faint">
              Recent
            </p>
            <ul className="flex flex-col gap-0.5">
              {recent.slice(0, 6).map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/projects/${p.id}`}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "flex flex-col gap-0.5 rounded-lg px-2.5 py-3 transition-colors hover:bg-raised/60",
                      pathname === `/projects/${p.id}` && "bg-raised/80",
                    )}
                  >
                    <span className="truncate text-[13px] text-ink">
                      {p.name}
                    </span>
                    <span className="mono truncate text-[10.5px] text-faint">
                      {p.stats.confirmed_count} confirmed ·{" "}
                      {compactInr(p.stats.estimated_total_paise)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex-1" />
        )}

        <div className="border-t border-line p-2">
          {!compact ? (
            <div className="mb-2 flex items-start gap-2 rounded-lg bg-raised/50 p-2.5">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent/80" />
              <p className="text-[11px] leading-relaxed text-faint">
                Anonymous workspace. Projects are tied to this browser and may
                not be recoverable after clearing browser data.
              </p>
            </div>
          ) : null}
          <button
            onClick={toggle}
            className={cn(
              "hidden h-8 w-full items-center gap-2 rounded-lg px-2 text-xs text-faint transition-colors hover:bg-raised hover:text-ink lg:flex",
              compact && "justify-center",
            )}
            aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
          >
            {compact ? (
              <ChevronsRight className="h-4 w-4" />
            ) : (
              <ChevronsLeft className="h-4 w-4" />
            )}
            {!compact ? "Collapse" : null}
          </button>
        </div>
      </aside>

      <div
        inert={mobileOpen && !isDesktop}
        className={cn(
          "flex min-w-0 flex-1 flex-col transition-[padding] duration-200",
          compact ? "lg:pl-[64px]" : "lg:pl-[248px]",
        )}
      >
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-bg/85 px-4 backdrop-blur lg:hidden">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setMobileOpen(true)}
            ref={openNavRef}
            aria-expanded={mobileOpen}
            aria-label="Open navigation"
          >
            <Menu className="h-4 w-4" />
          </Button>
          <Link href="/" className="flex-1" aria-label="BriefReady home">
            <Image src="/briefready-logo.png" alt="BriefReady" width={150} height={50} sizes="150px" className="h-[50px] w-[150px]" />
          </Link>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Search workspace"
            onClick={() => setCommandOpen(true)}
          >
            <Search className="h-4 w-4" />
          </Button>
        </header>
        <header className="workspace-topbar sticky top-0 z-30 hidden items-center justify-between gap-4 px-8 lg:flex">
          <div className="flex items-center gap-2 text-[13px] text-muted">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#e8ebf4] text-xs font-semibold">
              N
            </span>
            <span>Personal workspace</span>
            <ChevronRight className="h-3 w-3" />
            <span className="font-medium text-ink">
              {pathname === "/" ? "Dashboard" : "Projects"}
            </span>
          </div>
          <button
            onClick={() => setCommandOpen(true)}
            className="flex h-9 items-center gap-3 rounded-xl border border-line bg-white px-3 text-xs text-faint"
          >
            <Search className="h-3.5 w-3.5" /> Search workspace{" "}
            <kbd className="ml-7 rounded bg-raised px-1.5 py-0.5">⌘ K</kbd>
          </button>
        </header>
        <main id="main" className="min-w-0 flex-1">
          {children}
        </main>
      </div>
      {commandOpen && <CommandPalette
        open={commandOpen}
        onOpenChange={setCommandOpen}
        projects={recent}
      />}
    </div>
  );
}

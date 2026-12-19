"use client";

import Link from "next/link";
import { Brand } from "@/components/brand";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import {
  ChevronsLeft,
  ChevronsRight,
  ArrowLeft,
  LayoutDashboard,
  Menu,
  Plus,
  X,
  ChevronRight,
  FileText,
  FolderKanban,
  LogOut,
  Search,
  UserRound,
  Settings,
} from "lucide-react";
import { cn, formatMoney } from "@/lib/utils";
import { api, request } from "@/lib/api";
import type { ProjectSummary } from "@/lib/types";
import { projectSection, projectSections } from "@/components/project-navigation";
import { AccountIdentity } from "@/components/account-identity";
import { BrandLoader } from "@/components/brand-loader";
import { ClientAppShell } from "@/components/client-app-shell";
import { CommandPalette, type PaletteItem } from "@/components/command-palette";
import { Button, Progress } from "@/components/ui/primitives";
import { useResource } from "@/components/collaboration/shared";

const NAV = [
  { href: "/dashboard", label: "All Projects", icon: LayoutDashboard },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [accountProjectId, setAccountProjectId] = React.useState<string | null>(null);
  const routeProjectId = pathname.match(/^\/projects\/([^/]+)(?:\/|$)/)?.[1];
  const projectId = routeProjectId ?? (pathname === "/account" ? accountProjectId ?? undefined : undefined);
  const inProject = Boolean(routeProjectId || (pathname === "/account" && accountProjectId));
  const [collapsed, setCollapsed] = React.useState(false);
  const [isDesktop, setIsDesktop] = React.useState(false);
  const compact = collapsed && isDesktop;
  const openNavRef = React.useRef<HTMLButtonElement>(null);
  const closeNavRef = React.useRef<HTMLButtonElement>(null);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [recent, setRecent] = React.useState<ProjectSummary[]>([]);
  const [accessStatus, setAccessStatus] = React.useState<"checking" | "allowed" | "denied">("checking");
  const [accountRole, setAccountRole] = React.useState<"freelancer" | "client" | null>(null);
  const [commandOpen, setCommandOpen] = React.useState(false);
  const requiredRole = pathname.startsWith("/clients") ? "client"
    : pathname === "/account" ? "account"
      : pathname === "/new" || pathname === "/dashboard" || pathname.startsWith("/projects") ? "freelancer" : null;
  const isFreelancerWorkspace = requiredRole === "freelancer"
    || (pathname === "/account" && accountRole === "freelancer");
  const [projectContext, setProjectContext] = React.useState<{ name: string; client_name: string; currency: string; progress: number } | null>(null);

  React.useEffect(() => {
    const syncAccountProject = () => {
      const id = pathname === "/account"
        ? new URLSearchParams(window.location.search).get("project")
        : null;
      setAccountProjectId(id);
    };
    syncAccountProject();
    window.addEventListener("popstate", syncAccountProject);
    return () => window.removeEventListener("popstate", syncAccountProject);
  }, [pathname]);

  React.useEffect(() => {
    let alive = true;
    if (!requiredRole) {
      setAccountRole(null);
      setAccessStatus("allowed");
      return;
    }
    setAccessStatus("checking");
    request<{ account: { role: "freelancer" | "client" } | null }>("/api/account").then(({ account }) => {
      if (!alive) return;
      setAccountRole(account?.role ?? null);
      const allowed = !!account && (requiredRole === "account" || account.role === requiredRole);
      if (allowed) setAccessStatus("allowed");
      else {
        setAccessStatus("denied");
        const next = requiredRole === "account" ? "/" : `/${requiredRole}/login`;
        router.replace(next);
      }
    }).catch(() => {
      if (!alive) return;
      setAccessStatus("denied");
      router.replace(requiredRole === "account" ? "/" : `/${requiredRole}/login`);
    });
    return () => { alive = false; };
  }, [requiredRole, router]);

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
    const focusFrame = requestAnimationFrame(() => closeNavRef.current?.focus({ preventScroll: true }));
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", escape);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", escape);
      cancelAnimationFrame(focusFrame);
      opener?.focus({ preventScroll: true });
    };
  }, [mobileOpen, isDesktop]);

  React.useEffect(() => {
    const saved = window.localStorage.getItem("br.sidebar.collapsed");
    if (saved === "1") setCollapsed(true);
  }, []);

  React.useEffect(() => {
    let alive = true;
    if (!isFreelancerWorkspace || accessStatus !== "allowed") {
      setRecent([]);
      return () => { alive = false; };
    }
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
  }, [pathname, isFreelancerWorkspace, accessStatus]);

  React.useEffect(() => {
    if (!projectId) {
      setProjectContext(null);
      return;
    }
    let alive = true;
    setProjectContext(null);
    const loadProjectContext = () => {
      api.getProject(projectId).then((project) => {
        if (alive) setProjectContext({
          name: project.name,
          client_name: project.client_name,
          currency: project.currency,
          progress: project.stats.progress,
        });
      }).catch(() => {});
    };
    loadProjectContext();
    window.addEventListener("briefready:projects-changed", loadProjectContext);
    return () => {
      alive = false;
      window.removeEventListener("briefready:projects-changed", loadProjectContext);
    };
  }, [projectId]);

  React.useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((open) => !open);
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

  const paletteItems: PaletteItem[] = [
    { id: "dashboard", label: "Dashboard", detail: "Workspace overview", href: "/dashboard", icon: LayoutDashboard },
    { id: "projects", label: "All projects", detail: "Search and manage projects", href: "/projects", icon: FolderKanban },
    { id: "new-project", label: "New project", detail: "Create a brief from a client request", href: "/new", icon: Plus },
    ...recent.map((project) => ({
      id: project.id,
      label: project.name,
      detail: project.client_name || "Project workspace",
      href: `/projects/${project.id}`,
      icon: FileText,
    })),
  ];

  if (requiredRole && accessStatus !== "allowed") {
    return <main className="br-auth-loading"><BrandLoader label="Checking workspace access…" /></main>;
  }

  if (pathname === "/account" && accountRole === "client") {
    return <ClientAppShell>{children}</ClientAppShell>;
  }

  if (pathname === "/" || pathname.startsWith("/freelancer/") || pathname.startsWith("/client/")
    || pathname.startsWith("/clients") || pathname.startsWith("/design-preview")) {
    return <>{children}</>;
  }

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
          "fixed inset-y-0 left-0 z-50 flex shrink-0 flex-col border-r border-line bg-panel transition-[width,transform] duration-200",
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
            href="/dashboard"
            className="flex items-center gap-2 focus-visible:rounded"
            onClick={() => setMobileOpen(false)}
          >
            <Brand compact={compact} />
          </Link>
          {inProject ? (
            <button
              onClick={toggle}
              className="ml-auto hidden h-9 w-9 items-center justify-center rounded-lg text-faint transition-colors hover:bg-raised hover:text-ink lg:flex"
              aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
            >
              {compact ? <ChevronsRight className="h-4 w-4" /> : <ChevronsLeft className="h-4 w-4" />}
            </button>
          ) : null}
          <button
            className="ml-auto flex h-11 w-11 shrink-0 items-center justify-center rounded text-faint hover:bg-raised hover:text-ink lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            ref={closeNavRef}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {!inProject ? (
          <nav className="flex flex-col gap-1 px-3 py-5" aria-label="Primary">
            {NAV.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                onClick={() => setMobileOpen(false)}
                aria-current="page"
                className={cn(
                  "group flex h-11 items-center gap-2.5 rounded-lg bg-accent/10 px-2.5 text-[13px] font-medium text-accent transition-colors",
                  compact && "lg:justify-center lg:px-0",
                )}
                title={label}
              >
                <Icon className="h-4 w-4 shrink-0 text-accent" />
                {!compact ? <span className="truncate">{label}</span> : null}
              </Link>
            ))}
            <Link
              href="/new"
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
        ) : null}

        {inProject && (
          <React.Suspense fallback={null}>
            <ProjectNavigation pathname={`/projects/${projectId}`} inGroup={pathname.includes("/group")} inPlanner={pathname.includes("/planner")} inSettings={/\/(settings|delete)$/.test(pathname)} inBrief={pathname.includes("/brief/")} isAccount={pathname === "/account"} compact={compact} context={projectContext} onNavigate={() => setMobileOpen(false)} />
          </React.Suspense>
        )}

        {!compact && !inProject && recent.length > 0 ? (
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
                      {formatMoney(p.stats.estimated_total_paise, p.currency, p.currency_digits, true)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex-1" />
        )}

        {!inProject ? (
          <div className="border-t border-line p-2">
            <AccountIdentity compact={compact} />
            <Link
              href="/account"
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted transition-colors hover:bg-raised hover:text-ink",
                compact && "justify-center px-0",
                pathname === "/account" && "bg-accent/10 font-medium text-accent",
              )}
              aria-current={pathname === "/account" ? "page" : undefined}
              title="Account settings"
            >
              <UserRound className="h-4 w-4 shrink-0" />
              {!compact && <span>Account settings</span>}
            </Link>
            <button
              onClick={toggle}
              className={cn(
                "hidden h-8 w-full items-center gap-2 rounded-lg px-2 text-xs text-faint transition-colors hover:bg-raised hover:text-ink lg:flex",
                compact && "justify-center",
              )}
              aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
            >
              {compact ? <ChevronsRight className="h-4 w-4" /> : <ChevronsLeft className="h-4 w-4" />}
              {!compact ? "Collapse" : null}
            </button>
          </div>
        ) : null}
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
          {inProject && projectId ? (
            <Link href="/dashboard" className="flex-1" aria-label="All projects">
              <Brand />
            </Link>
          ) : (
            <Link href="/dashboard" className="flex-1" aria-label="BriefReady home">
              <Brand />
            </Link>
          )}
          <Button
            variant="ghost"
            size="icon"
            aria-label="Search workspace"
            title="Search workspace"
            onClick={() => setCommandOpen(true)}
          >
            <Search className="h-4 w-4" />
          </Button>
          {inProject && projectId ? (
            <>
              <Link
                href={`/projects/${projectId}/settings`}
                aria-label="Project settings"
                title="Project settings"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted transition-colors hover:bg-raised hover:text-ink"
              >
                <Settings className="h-4 w-4" />
              </Link>
              <LogoutAction iconOnly onLogout={() => setMobileOpen(false)} />
            </>
          ) : (
            <>
              <LogoutAction iconOnly onLogout={() => setMobileOpen(false)} />
            </>
          )}
        </header>
        <header className="workspace-topbar sticky top-0 z-30 hidden items-center justify-between gap-4 px-8 lg:flex">
          <div className="flex items-center gap-2 text-[13px] text-muted">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-raised text-xs font-semibold">
              N
            </span>
            <Link href="/dashboard" className="transition-colors hover:text-ink hover:underline underline-offset-4">Personal workspace</Link>
            {!inProject || pathname === "/account" ? (
              <>
                <ChevronRight className="h-3 w-3" />
              <Link href={pathname === "/account" ? (projectId ? `/account?project=${encodeURIComponent(projectId)}` : "/account") : "/dashboard"} className="font-medium text-ink transition-colors hover:text-accent hover:underline underline-offset-4">
                {pathname === "/account" ? "Account settings" : pathname === "/" ? "All Projects" : "Projects"}
              </Link>
              </>
            ) : null}
          </div>
          <div className="flex items-center gap-3">
            {inProject && projectContext ? (
              <div
                role="meter"
                aria-label="Project progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={projectContext.progress}
                aria-valuetext={`${Math.round(projectContext.progress)}% complete`}
                className="flex h-9 min-w-[170px] items-center gap-2 rounded-xl border border-line bg-white px-3 text-xs text-muted"
              >
                <span className="shrink-0">Progress</span>
                <Progress value={projectContext.progress} className="w-14" />
                <span className="mono min-w-8 text-right">{Math.round(projectContext.progress)}%</span>
              </div>
            ) : null}
            <button
              type="button"
              onClick={() => setCommandOpen(true)}
              aria-label="Search workspace"
              title="Search workspace (⌘K)"
              className="flex h-9 shrink-0 items-center gap-2 rounded-xl border border-line bg-white px-3 text-xs text-faint transition-colors hover:border-accent/30 hover:text-ink"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden xl:inline">Search workspace</span>
              <kbd className="rounded bg-raised px-1.5 py-0.5 text-[10px]">⌘ K</kbd>
            </button>
            {inProject && projectId ? (
              <Link
                href={`/projects/${projectId}/settings`}
                aria-label="Project settings"
                title="Project settings"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-line bg-white text-muted transition-colors hover:border-accent/30 hover:text-accent"
              >
                <Settings className="h-4 w-4" />
              </Link>
            ) : null}
            <LogoutAction iconOnly />
          </div>
        </header>
        {pathname === "/account" ? children : <main id="main" className="min-w-0 flex-1">{children}</main>}
      </div>
      <CommandPalette open={commandOpen} onOpenChange={setCommandOpen} items={paletteItems} />
    </div>
  );
}


function ProjectNavigation({ pathname, inGroup, inPlanner, inSettings, inBrief, isAccount, compact, context, onNavigate }: { pathname: string; inGroup: boolean; inPlanner: boolean; inSettings: boolean; inBrief: boolean; isAccount: boolean; compact: boolean; context: { name: string; client_name: string; currency: string } | null; onNavigate: () => void }) {
  const currentTab = useSearchParams().get("tab");
  const active = isAccount ? "" : inGroup ? "group" : inPlanner ? "planner"
    : inSettings ? "settings" : inBrief ? "brief" : projectSection(currentTab);
  const projectId = pathname.match(/^\/projects\/([^/]+)/)?.[1];
  const group = useResource<{ created: boolean }>(
    projectId ? `/collaboration/owner/${projectId}/group` : null,
  );
  const unread = useResource<{ chat: number; activity: number }>(
    projectId && group.data?.created ? `/collaboration/owner/${projectId}/unread` : null,
  );
  const sectionNotifications = useResource<{
    brief: number; brief_approvals?: number; brief_history?: number; questions: number; request: number; costs: number; planner_progress: number;
  }>(projectId ? `/collaboration/owner/${projectId}/notifications` : null);
  const hasGroupUnread = (unread.data?.chat ?? 0) + (unread.data?.activity ?? 0) > 0;
  const hasSectionUnread = (id: string) => {
    if (id === "group") return hasGroupUnread;
    if (id === "clarification") return (sectionNotifications.data?.questions ?? 0) > 0;
    if (id === "planner") return (sectionNotifications.data?.planner_progress ?? 0) > 0;
    if (id === "brief") return [sectionNotifications.data?.brief, sectionNotifications.data?.brief_approvals,
      sectionNotifications.data?.brief_history].some(count => (count ?? 0) > 0);
    if (id === "request") return (sectionNotifications.data?.request ?? 0) > 0;
    if (id === "costs") return (sectionNotifications.data?.costs ?? 0) > 0;
    return false;
  };
  return (
    <nav aria-label="Project sections" className="flex h-[calc(100dvh-74px)] min-h-0 flex-none flex-col px-3 py-3">
      {!compact && context ? (
        <div className="mb-4 rounded-xl border border-line bg-white px-3 py-3">
          <p className="truncate text-[14px] font-semibold text-ink">{context.name}</p>
          <p className="mt-1 truncate text-[12px] text-muted">{context.client_name || "No client name"} · {context.currency}</p>
        </div>
      ) : null}
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {projectSections.filter(({ id }) => id !== "settings").map(({ id, label, icon: Icon }) => (
          <Link key={id} href={id === "group" ? `${pathname}/group` : `${pathname}?tab=${id}`} onClick={onNavigate} scroll={false} title={label} aria-label={hasSectionUnread(id) ? `${label}, unread updates` : label}
            aria-current={!isAccount && id === active ? "page" : undefined}
            className={cn("flex min-h-10 shrink-0 items-center gap-2.5 rounded-lg px-2.5 text-[13px]", compact && "justify-center px-0",
              id === active ? "bg-accent/10 font-medium text-accent" : "text-muted hover:bg-raised hover:text-ink")}>
            <span className="relative inline-flex shrink-0">
              <Icon className="h-4 w-4" />
              {hasSectionUnread(id) && <span className="br-unread-dot br-sidebar-unread-dot" aria-hidden="true" />}
            </span>
            {!compact && <span>{label}</span>}
          </Link>
        ))}
      </div>
      <div className="mt-auto flex flex-col gap-1 border-t border-line pt-3">
        <Link
          href="/dashboard"
          onClick={onNavigate}
          title="Back to Dashboard"
          className={cn(
            "flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted transition-colors hover:bg-raised hover:text-ink",
            compact && "justify-center px-0",
          )}
        >
          <ArrowLeft className="h-4 w-4 shrink-0" />
          {!compact && <span>Back to Dashboard</span>}
        </Link>
        <AccountIdentity compact={compact} />
        <Link
          href={projectId ? `/account?project=${encodeURIComponent(projectId)}` : "/account"}
          onClick={onNavigate}
          title="Account settings"
          aria-label="Account settings"
          aria-current={isAccount ? "page" : undefined}
          className={cn(
            "flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted transition-colors hover:bg-raised hover:text-ink",
            compact && "justify-center px-0",
            isAccount && "bg-accent/10 font-medium text-accent",
          )}
        >
          <UserRound className="h-4 w-4 shrink-0" />
          {!compact && <span>Account settings</span>}
        </Link>
      </div>
    </nav>
  );
}

function LogoutAction({ compact, iconOnly = false, onLogout }: { compact?: boolean; iconOnly?: boolean; onLogout?: () => void }) {
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");

  const signOut = async () => {
    setBusy(true);
    setError("");
    try {
      await request<void>("/api/account/session", { method: "DELETE" });
      onLogout?.();
      router.replace("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not sign out.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="min-w-0">
    <Button
      type="button"
      variant="ghost"
      size={iconOnly ? "icon" : undefined}
      className={cn(
        iconOnly
          ? "h-9 w-9 shrink-0 rounded-xl border border-line bg-white text-muted"
          : "flex min-h-10 w-full items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted",
        !iconOnly && compact && "justify-center px-0",
        "transition-colors hover:bg-raised hover:text-ink",
      )}
      aria-label="Sign out"
      title="Sign out"
      disabled={busy}
      onClick={() => void signOut()}
    >
      <LogOut className="h-4 w-4 shrink-0" />
      {!iconOnly && !compact && <span>{busy ? "Signing out…" : "Sign out"}</span>}
    </Button>
    {error && <p role="alert" className="px-2 py-1 text-xs text-danger">{error}</p>}
  </div>;
}

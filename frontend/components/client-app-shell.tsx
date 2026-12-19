"use client";

import { Brand } from "@/components/brand";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import * as React from "react";
import {
  ArrowLeft, Briefcase, ChevronsLeft, ChevronsRight, FileText, LayoutDashboard,
  ListChecks, LogOut, Menu, MessageSquare, Plus, Search, Settings, Users, X,
} from "lucide-react";
import { AccountIdentity } from "@/components/account-identity";
import { CommandPalette, type PaletteItem } from "@/components/command-palette";
import { Button } from "@/components/ui/primitives";
import { call, useResource } from "@/components/collaboration/shared";
import type { SharedProject } from "@/components/collaboration/shared";

type Connection = { id: string; name: string; freelancer: string; status: string };

export function ClientAppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [accountProjectId, setAccountProjectId] = React.useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [collapsed, setCollapsed] = React.useState(false);
  const [isDesktop, setIsDesktop] = React.useState(false);
  const [loggingOut, setLoggingOut] = React.useState(false);
  const [logoutError, setLogoutError] = React.useState("");
  const [commandOpen, setCommandOpen] = React.useState(false);
  const compact = collapsed && isDesktop;
  const isAccount = pathname === "/account";
  const isConnectionForm = pathname === "/clients/connect";
  const routeProjectId = isConnectionForm ? undefined : pathname.match(/^\/clients\/([^/]+)(?:\/|$)/)?.[1];
  const projectId = routeProjectId ?? (isAccount ? accountProjectId ?? undefined : undefined);
  const projectResource = useResource<SharedProject>(
    projectId ? `/collaboration/client/${projectId}/project` : null);
  const listResource = useResource<{ projects: Connection[] }>(projectId || isConnectionForm ? null : "/client/projects");
  const project = projectResource.data;
  const section = projectId && !isAccount ? pathname.slice(`/clients/${projectId}`.length).split("/").filter(Boolean) : [];
  const tab = section[0] ?? "";
  const permissions = project?.permissions ?? [];
  const showGroup = permissions.some(permission => ["chat", "activity", "comment", "reversal"].includes(permission));
  const groupUnread = useResource<{ chat: number; activity: number }>(
    projectId && showGroup ? `/collaboration/client/${projectId}/unread` : null,
  );
  const sectionNotifications = useResource<{
    brief: number; questions: number; request: number; costs: number; planner_progress: number;
  }>(projectId ? `/collaboration/client/${projectId}/notifications` : null);
  const hasGroupUnread = (groupUnread.data?.chat ?? 0) + (groupUnread.data?.activity ?? 0) > 0;
  const links = [
    { id: "", label: "Overview", icon: LayoutDashboard, allowed: true },
    { id: "questions", label: "Questions", icon: MessageSquare, allowed: permissions.includes("answer") },
    { id: "brief", label: "Project Brief", icon: FileText, allowed: permissions.includes("brief") },
    { id: "progress", label: "Project Progress", icon: ListChecks, allowed: permissions.includes("progress") || permissions.includes("tasks") },
    { id: "group", label: "Project Group", icon: Users, allowed: showGroup },
  ];

  React.useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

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
    if (window.localStorage.getItem("br.sidebar.collapsed") === "1") setCollapsed(true);
  }, []);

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

  const paletteItems: PaletteItem[] = [
    { id: "client-projects", label: "My Projects", detail: "All connected projects", href: "/clients", icon: Briefcase },
    { id: "client-connect", label: "Add project", detail: "Connect with access credentials", href: "/clients/connect", icon: Plus },
    ...(listResource.data?.projects ?? []).map((row) => ({
      id: row.id,
      label: row.name,
      detail: row.freelancer || "Connected project",
      href: row.status === "reconnect" ? `/clients/connect?reconnect=${row.id}` : `/clients/${row.id}`,
      icon: FileText,
    })),
  ];

  const toggleSidebar = () => {
    setCollapsed(value => {
      window.localStorage.setItem("br.sidebar.collapsed", value ? "0" : "1");
      return !value;
    });
  };

  const logout = async () => {
    setLoggingOut(true);
    setLogoutError("");
    try {
      await call<void>("/account/session", "DELETE");
      router.replace("/");
      router.refresh();
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : "Could not sign out.");
    } finally {
      setLoggingOut(false);
    }
  };

  const navLink = (href: string, label: string, Icon: typeof LayoutDashboard, active: boolean, unread = false) => (
    <Link key={href} href={href} aria-current={active ? "page" : undefined}
      aria-label={unread ? `${label}, unread updates` : label} title={label} onClick={() => setMobileOpen(false)}
      className={`flex min-h-10 shrink-0 items-center gap-2.5 rounded-lg px-2.5 text-[13px] transition-colors ${compact ? "lg:justify-center lg:px-0" : ""} ${active
        ? "bg-accent/10 font-medium text-accent"
        : "text-muted hover:bg-raised hover:text-ink"}`}>
      <span className="relative inline-flex shrink-0">
        <Icon className="h-4 w-4" />
        {unread && <span className="br-unread-dot br-sidebar-unread-dot" aria-hidden="true" />}
      </span>
      {!compact && <span className="truncate">{label}</span>}
    </Link>
  );

  return <div className="min-h-dvh bg-bg text-ink">
    {mobileOpen && <button className="fixed inset-0 z-40 bg-black/50 lg:hidden" aria-label="Close navigation"
      onClick={() => setMobileOpen(false)} />}
    <aside className={`fixed inset-y-0 left-0 z-50 flex shrink-0 flex-col border-r border-line bg-panel transition-[width,transform] duration-200 ${compact ? "w-[64px]" : "w-[min(280px,calc(100vw-3rem))] lg:w-[248px]"} ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}>
      <div className={`flex h-[74px] items-center gap-2 border-b border-line px-5 ${compact ? "lg:justify-center lg:px-0" : ""}`}>
        <Link href="/clients" className="shrink-0" aria-label="BriefReady client workspace">
          <Brand compact={compact} />
        </Link>
        {projectId ? <button onClick={toggleSidebar}
          className="ml-auto hidden h-9 w-9 items-center justify-center rounded-lg text-faint transition-colors hover:bg-raised hover:text-ink lg:flex"
          aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}>
          {compact ? <ChevronsRight className="h-4 w-4" /> : <ChevronsLeft className="h-4 w-4" />}
        </button> : null}
        <button className="ml-auto flex h-10 w-10 items-center justify-center text-faint hover:bg-raised lg:hidden"
          onClick={() => setMobileOpen(false)} aria-label="Close navigation"><X className="h-4 w-4" /></button>
      </div>

      {projectId && (project || isAccount) ? <nav aria-label="Client project sections" className="flex h-[calc(100dvh-74px)] min-h-0 flex-none flex-col px-3 py-3">
        {!compact ? <div className="mb-4 rounded-xl border border-line bg-white px-3 py-3">
          <p className="truncate text-[14px] font-semibold text-ink">{project?.name ?? "Loading project…"}</p>
          <p className="mt-1 truncate text-[12px] text-muted">{project?.freelancer || "Freelancer"} · Client view</p>
        </div> : null}
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
          {links.filter(link => link.allowed && (!isAccount || Boolean(project))).map(link => navLink(
            link.id ? `/clients/${projectId}/${link.id}` : `/clients/${projectId}`,
            link.label, link.icon, !isAccount && tab === link.id,
            link.id === "group" ? hasGroupUnread
              : link.id === "brief" ? (sectionNotifications.data?.brief ?? 0) > 0
                : link.id === "questions" ? (sectionNotifications.data?.questions ?? 0) > 0
                  : link.id === "progress" ? (sectionNotifications.data?.planner_progress ?? 0) > 0
                    : false))}
        </div>
        <div className="mt-auto flex flex-col gap-1 border-t border-line pt-3">
          {navLink("/clients", "Back to dashboard", ArrowLeft, false)}
          <AccountIdentity compact={compact} />
          <Link href={projectId ? `/account?project=${encodeURIComponent(projectId)}` : "/account"} onClick={() => setMobileOpen(false)} title="Account settings"
            aria-label="Account settings"
            aria-current={isAccount ? "page" : undefined}
            className={`flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted transition-colors hover:bg-raised hover:text-ink ${compact ? "lg:justify-center lg:px-0" : ""} ${isAccount ? "bg-accent/10 font-medium text-accent" : ""}`}>
            <Settings className="h-4 w-4 shrink-0" />{!compact && <span>Account settings</span>}
          </Link>
        </div>
      </nav> : <nav aria-label="Client workspace" className="flex flex-col gap-1 px-3 py-5">
        {navLink("/clients", "My Projects", Briefcase, pathname === "/clients")}
        {navLink("/clients/connect", "Add Project", Plus, isConnectionForm)}
        {!compact ? <div className="mt-3 border-t border-line pt-3">
          <p className="px-2.5 pb-1.5 text-xs uppercase tracking-[0.12em] text-faint">Recent</p>
          <div className="flex flex-col gap-0.5">
            {(listResource.data?.projects ?? []).slice(0, 6).map(row => <Link key={row.id}
              href={row.status === "reconnect" ? `/clients/connect?reconnect=${row.id}` : `/clients/${row.id}`}
              onClick={() => setMobileOpen(false)} className="flex flex-col gap-0.5 rounded-lg px-2.5 py-3 hover:bg-raised/60">
              <span className="truncate text-[13px] text-ink">{row.name}</span>
              <span className="truncate text-[10.5px] text-faint">{row.freelancer}</span>
            </Link>)}
          </div>
        </div> : null}
      </nav>}

      {!projectId ? <div className="mt-auto border-t border-line p-2">
        <AccountIdentity compact={compact} />
        <Link href="/account" onClick={() => setMobileOpen(false)} title="Account settings"
          aria-label="Account settings"
          aria-current={pathname === "/account" ? "page" : undefined}
          className={`flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-[13px] text-muted transition-colors hover:bg-raised hover:text-ink ${compact ? "lg:justify-center lg:px-0" : ""} ${pathname === "/account" ? "bg-accent/10 font-medium text-accent" : ""}`}>
          <Settings className="h-4 w-4 shrink-0" />{!compact && <span>Account settings</span>}
        </Link>
        <button onClick={toggleSidebar}
          className={`mt-1 hidden h-8 w-full items-center gap-2 rounded-lg px-2 text-xs text-faint transition-colors hover:bg-raised hover:text-ink lg:flex ${compact ? "justify-center" : ""}`}
          aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}>
          {compact ? <ChevronsRight className="h-4 w-4" /> : <ChevronsLeft className="h-4 w-4" />}
          {!compact && <span>Collapse</span>}
        </button>
      </div> : null}
    </aside>

    <div className={`flex min-h-dvh min-w-0 flex-col transition-[padding] duration-200 ${compact ? "lg:pl-[64px]" : "lg:pl-[248px]"}`}>
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-bg/85 px-4 backdrop-blur lg:hidden">
        <button type="button" onClick={() => setMobileOpen(true)} aria-label="Open navigation"
          className="flex h-10 w-10 items-center justify-center rounded-lg text-muted hover:bg-raised"><Menu className="h-4 w-4" /></button>
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{project?.name ?? (isConnectionForm ? "Add project" : "My Projects")}</span>
        <Button type="button" variant="ghost" size="icon" aria-label="Search workspace" title="Search workspace"
          onClick={() => setCommandOpen(true)} className="h-8 w-8 shrink-0">
          <Search className="h-4 w-4" />
        </Button>
        {projectId ? (
          <Link href={`/clients/${projectId}/settings`} aria-label="Project settings" title="Project settings"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-raised hover:text-ink">
            <Settings className="h-4 w-4" />
          </Link>
        ) : null}
        <Button type="button" variant="ghost" size="icon" aria-label="Sign out" title="Sign out" disabled={loggingOut} onClick={() => void logout()}>
          <LogOut className="h-4 w-4" />
        </Button>
      </header>
      <header className="workspace-topbar sticky top-0 z-30 hidden h-14 items-center justify-end gap-3 border-b border-line bg-bg/85 px-8 backdrop-blur lg:flex">
        <button type="button" onClick={() => setCommandOpen(true)} aria-label="Search workspace" title="Search workspace (⌘K)"
          className="flex h-9 shrink-0 items-center gap-2 rounded-xl border border-line bg-white px-3 text-xs text-faint transition-colors hover:border-accent/30 hover:text-ink">
          <Search className="h-3.5 w-3.5" />
          <span className="hidden xl:inline">Search workspace</span>
          <kbd className="rounded bg-raised px-1.5 py-0.5 text-[10px]">⌘ K</kbd>
        </button>
        {projectId ? (
          <Link href={`/clients/${projectId}/settings`} aria-label="Project settings" title="Project settings"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-line bg-white text-muted hover:border-accent/30 hover:text-accent">
            <Settings className="h-4 w-4" />
          </Link>
        ) : null}
        <Button type="button" variant="ghost" size="icon" aria-label="Sign out" title="Sign out" disabled={loggingOut} onClick={() => void logout()} className="h-9 w-9 rounded-xl border border-line bg-white">
          <LogOut className="h-4 w-4" />
        </Button>
      </header>
      {logoutError && <p role="alert" className="absolute right-8 top-16 z-50 rounded-lg border border-danger/30 bg-white px-3 py-2 text-xs text-danger">{logoutError}</p>}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
    <CommandPalette open={commandOpen} onOpenChange={setCommandOpen} items={paletteItems} />
  </div>;
}

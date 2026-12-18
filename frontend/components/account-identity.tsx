"use client";

import React from "react";
import { request } from "@/lib/api";

type Account = { name: string; email: string; role: "freelancer" | "client" };

export function AccountIdentity({ compact = false, variant = "sidebar" }: {
  compact?: boolean;
  variant?: "sidebar" | "header";
}) {
  const [account, setAccount] = React.useState<Account | null>(null);

  React.useEffect(() => {
    let alive = true;
    const load = () => request<{ account: Account | null }>("/api/account")
      .then(({ account: current }) => { if (alive) setAccount(current); })
      .catch(() => { if (alive) setAccount(null); });
    void load();
    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("briefready-workspace");
    channel?.addEventListener("message", load);
    window.addEventListener("focus", load);
    return () => {
      alive = false;
      channel?.close();
      window.removeEventListener("focus", load);
    };
  }, []);

  if (!account) return null;
  const name = account.name.trim() || (account.role === "client" ? "Client account" : "Freelancer account");
  const initials = name.split(/\s+/).slice(0, 2).map(part => part[0]?.toUpperCase() ?? "").join("");

  return <div className={`br-account-identity br-account-identity-${variant}${compact ? " is-compact" : ""}`} title={`${name} · ${account.email}`}>
    <span className="br-account-avatar" aria-hidden="true">{initials || "A"}</span>
    {!compact && <span className="br-account-identity-copy"><strong>{name}</strong><small>{account.email}</small></span>}
  </div>;
}

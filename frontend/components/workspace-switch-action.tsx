"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { ArrowLeftRight } from "lucide-react";
import { call } from "@/components/collaboration/shared";

export function WorkspaceSwitchAction({ role, className }: {
  role: "freelancer" | "client";
  className?: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const next = role === "freelancer" ? "client" : "freelancer";

  const switchWorkspace = async () => {
    setBusy(true);
    setError("");
    try {
      await call<void>("/account/session", "DELETE");
      router.replace(`/${next}/login`);
      router.refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not switch workspace.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="min-w-0">
    <button type="button" className={className} disabled={busy} onClick={() => void switchWorkspace()}>
      <ArrowLeftRight size={16} />
      <span>{busy ? "Switching…" : `Switch to ${next === "client" ? "Client" : "Freelancer"}`}</span>
    </button>
    {error && <p role="alert" className="mt-1 text-xs text-danger">{error}</p>}
  </div>;
}

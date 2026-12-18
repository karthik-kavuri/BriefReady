"use client";

import React, { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Button, Input } from "@/components/ui/primitives";
import { call, Feedback, Panel, SecretInput, useAction } from "@/components/collaboration/shared";

function Connect() {
  const router = useRouter();
  const reconnect = useSearchParams().get("reconnect");
  const [token, setToken] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [verified, setVerified] = React.useState(false);
  const [projectName, setProjectName] = React.useState("");
  const [freelancerName, setFreelancerName] = React.useState("");
  const action = useAction();
  return <main id="main"><Panel title={reconnect ? "Reconnect project" : "Connect a project"} back="/clients"
    intro="Enter the access token and password your freelancer assigned you.">
    <form className="br-sheet br-form connection-form" onSubmit={e => { e.preventDefault(); void action.run(async () => {
      if (!verified) {
        const result = await call<{ project_label: string; freelancer_label: string }>("/client/verify", "POST", { token: token.trim(), password });
        setProjectName(result.project_label); setFreelancerName(result.freelancer_label); setVerified(true);
        return;
      }
      await call("/client/projects", "POST", { token: token.trim(), password, reconnect_id: reconnect,
        project_label: projectName.trim(), freelancer_label: freelancerName.trim() });
      setPassword(""); setToken(""); router.push("/clients");
    }); }}>
      <div className="space-y-1"><label htmlFor="project-access-token">Access token</label><Input id="project-access-token" aria-describedby="access-token-hint" value={token} onChange={e => { setToken(e.target.value); setVerified(false); }} required minLength={20} maxLength={100} autoComplete="off" /><small id="access-token-hint" className="block text-muted">Use the individual token from your freelancer.</small></div>
      <SecretInput name="Password" value={password} onChange={value => { setPassword(value); setVerified(false); }} />
      {verified && <>
        <p role="status" className="text-sm text-muted">Credentials verified. Choose how these names appear in your dashboard.</p>
        <label>Your project name<Input value={projectName} required maxLength={200} onChange={e => setProjectName(e.target.value)} /></label>
        <label>Freelancer name<Input value={freelancerName} required maxLength={200} onChange={e => setFreelancerName(e.target.value)} /></label>
      </>}
      <Feedback error={action.error} busy={action.busy} />
      <div className="br-actions"><Link href="/clients">Cancel</Link>
        <Button type="submit" variant="primary" disabled={action.busy}>{verified ? (reconnect ? "Reconnect project" : "Add project") : "Verify credentials"}</Button></div>
    </form>
  </Panel></main>;
}

export default function ConnectPage() { return <Suspense><Connect /></Suspense>; }

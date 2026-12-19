"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { CurrencyPicker } from "@/components/currency-picker";
import { Button, Input, Textarea } from "@/components/ui/primitives";
import { subscribeLive } from "@/components/collaboration/shared";

const sample = "Build an online clothing store with a browsable catalogue and cash on delivery. I will provide product photos. Launch before our spring collection announcement.";

export default function NewProjectPage() {
  const router = useRouter();
  const [step, setStep] = React.useState(1);
  const [name, setName] = React.useState("");
  const [client, setClient] = React.useState("");
  const [currency, setCurrency] = React.useState("INR");
  const [request, setRequest] = React.useState("");
  const [pending, setPending] = React.useState<Project | null>(null);
  const [creating, setCreating] = React.useState(false);
  const [failure, setFailure] = React.useState("");

  const pendingId = pending?.id;
  const jobStatus = (pending?.analysis_operation ?? pending?.operation)?.status;
  React.useEffect(() => {
    if (!pendingId) return;
    let cancelled = false;
    const check = async () => {
      try {
        const project = await api.getProject(pendingId);
        if (cancelled) return;
        setPending(project);
        const operation = project.analysis_operation ?? project.operation;
        if (operation?.status === "done") {
          window.location.href = `/projects/${project.id}`;
          return;
        }
        if (operation?.status === "failed") {
          setFailure(operation.error || "Analysis failed. You can retry with the same request.");
        }
      } catch {
        // Keep the current view; a later change event or retry will refresh it.
      }
    };
    void check();
    const notify = () => { if (!document.hidden) void check(); };
    window.addEventListener("focus", notify);
    const stop = subscribeLive(`/projects/${pendingId}`, notify);
    return () => { cancelled = true; stop(); window.removeEventListener("focus", notify); };
  }, [pendingId]);

  const busy = creating || ["queued", "running"].includes(jobStatus ?? "");
  const analyse = async () => {
    setCreating(true);
    setFailure("");
    try {
      const result = pending
        ? await api.analyzeRequest(pending.id, request.trim(), true)
        : await api.createProject({ name: name.trim(), client_name: client.trim(), currency, request_text: request.trim() }, true);
      setPending(result);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : "Could not start analysis.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="new-project-page">
      <main className="new-project-main">
        <form className="new-project-card" onSubmit={(event) => { event.preventDefault(); if (step === 1) setStep(2); else void analyse(); }}>
          <div className="new-project-heading">
            <h1>{step === 1 ? "Project details" : "Client request"}</h1>
            <p>Step {step} of 2</p>
          </div>
          {step === 1 ? (
            <div className="new-project-fields">
              <label>Project name<Input value={name} onChange={(event) => setName(event.target.value)} required maxLength={200} autoFocus /></label>
              <label>Client name <span>(optional)</span><Input value={client} onChange={(event) => setClient(event.target.value)} maxLength={200} /></label>
              <div><p className="new-project-label">Project currency</p><CurrencyPicker value={currency} onChange={setCurrency} /></div>
            </div>
          ) : (
            <div className="new-project-fields">
              <label>Original client request<Textarea rows={8} value={request} onChange={(event) => setRequest(event.target.value)} maxLength={12000} disabled={busy} placeholder="Paste the original message from your client." /></label>
              {!busy ? <button type="button" className="new-project-example" onClick={() => setRequest(sample)}>Load example request</button> : null}
              {busy ? <p role="status" className="new-project-status">{(pending?.analysis_operation ?? pending?.operation)?.message || "Starting project analysis…"}</p> : null}
              {failure ? <p role="alert" className="new-project-error">{failure}</p> : null}
            </div>
          )}
          <div className="new-project-actions">
            <Button type="button" variant="ghost" disabled={busy} onClick={() => { if (step === 1) router.push("/dashboard"); else setStep(1); }}>Back</Button>
            {pending && failure ? <Link className="new-project-open" href={`/projects/${pending.id}?tab=request`}>Open project</Link> : null}
            <Button type="submit" variant="primary" loading={busy} disabled={step === 1 ? !name.trim() : request.trim().length < 4}>
              {step === 1 ? "Continue" : failure ? "Retry analysis" : "Analyse request"} <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </form>
      </main>
    </div>
  );
}

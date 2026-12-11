"use client";
import * as React from "react";
import { FileText, ShieldCheck, Sparkles, Wand2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, Textarea } from "@/components/ui/primitives";

export function PasteBox({
  onSubmit,
  onSample,
  loading,
  sampleLoading,
  error,
  autoFocus,
  placeholder,
  submitLabel = "Analyze request",
  compact,
  hideGuidance,
}: {
  onSubmit: (text: string) => void;
  onSample?: () => void;
  loading?: boolean;
  sampleLoading?: boolean;
  error?: string | null;
  autoFocus?: boolean;
  placeholder?: string;
  submitLabel?: string;
  compact?: boolean;
  hideGuidance?: boolean;
}) {
  const [text, setText] = React.useState("");
  const [showPrivacy, setShowPrivacy] = React.useState(false);
  const [stageIdx, setStageIdx] = React.useState(0);
  const ref = React.useRef<HTMLTextAreaElement>(null);
  const busy = loading || sampleLoading;
  const STAGES = [
    "Reviewing client request…",
    "Extracting requirements…",
    "Validating supporting evidence…",
    "Identifying missing decisions & questions…",
    "Generating your editable draft brief…",
  ];
  const submit = () => {
    if (text.trim().length >= 8 && !busy) onSubmit(text.trim());
  };
  React.useEffect(() => {
    if (autoFocus) ref.current?.focus();
  }, [autoFocus]);
  React.useEffect(() => {
    if (!busy) {
      setStageIdx(0);
      return;
    }
    const id = window.setInterval(() => {
      setStageIdx((i) => (i < STAGES.length - 1 ? i + 1 : i));
    }, 1800);
    return () => window.clearInterval(id);
  }, [busy, STAGES.length]);
  return (
    <section className={cn("request-composer", compact && "!p-4")}>
      <div className="mb-4 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#edf0fc] text-info">
            <FileText className="h-4 w-4" />
          </span>
          <h2 className="section-heading">Start with the client’s words</h2>
        </div>
        <span className="text-xs text-faint">
          {text.length.toLocaleString()}/8,000
        </span>
      </div>
      <Textarea
        ref={ref}
        value={text}
        maxLength={8000}
        disabled={busy}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
            e.preventDefault();
            submit();
          }
        }}
        rows={compact ? 3 : 6}
        aria-label="Client request text"
        placeholder={
          placeholder ??
          "Paste a project request from a chat or email…\n\n“Build a modern e-commerce website with online payments, a simple admin dashboard and mobile support. I need it quickly.”"
        }
      />
      {error && (
        <p
          role="alert"
          className="mt-3 rounded-xl bg-danger/10 p-3 text-sm text-danger"
        >
          {error}
        </p>
      )}
      {busy && (
        <div
          role="status"
          className="mt-3 flex items-center gap-2 rounded-xl bg-[#edf0fc] p-3 text-sm text-info"
        >
          <Sparkles className="h-4 w-4 animate-pulse" />
          {STAGES[stageIdx]}
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          size="lg"
          loading={loading}
          disabled={text.trim().length < 8 || !!sampleLoading}
          onClick={submit}
        >
          <Wand2 className="h-4 w-4" />
          {submitLabel}
        </Button>
        {onSample && (
          <Button
            variant="ghost"
            onClick={onSample}
            disabled={!!loading}
            loading={sampleLoading}
          >
            <Sparkles className="h-4 w-4" />
            Try an example
          </Button>
        )}
        <span className="ml-auto hidden text-xs text-faint sm:block">
          ⌘ / Ctrl + Enter
        </span>
      </div>
      {!hideGuidance && <p className="mt-4 text-xs leading-relaxed text-muted">
        You’ll receive a draft brief, deliverables checklist and prioritized
        client questions.
      </p>}
      <div className="mt-4 border-t border-line pt-3">
        <button
          onClick={() => setShowPrivacy(!showPrivacy)}
          aria-expanded={showPrivacy}
          className="flex items-center gap-1.5 text-xs text-faint"
        >
          <ShieldCheck className="h-3.5 w-3.5" />
          Remove confidential information before analysis
        </button>
        {showPrivacy && (
          <p className="mt-2 text-xs leading-relaxed text-muted">
            Requests are stored in your private anonymous workspace and may be
            sent to the configured external AI provider. Remove passwords, API
            keys and sensitive personal information. Review extracted findings
            before sharing.
          </p>
        )}
      </div>
    </section>
  );
}

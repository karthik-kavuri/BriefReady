"use client";

import * as React from "react";
import { ArrowRight, Sparkles, Wand2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, Card, SectionLabel, Textarea } from "@/components/ui/primitives";

export function PasteBox({
  onSubmit,
  onSample,
  loading,
  sampleLoading,
  error,
  autoFocus,
  placeholder,
  submitLabel = "Analyse request",
  compact,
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
}) {
  const [text, setText] = React.useState("");
  const [showPrivacy, setShowPrivacy] = React.useState(false);
  const ref = React.useRef<HTMLTextAreaElement>(null);

  React.useEffect(() => {
    if (autoFocus) ref.current?.focus();
  }, [autoFocus]);

  const submit = () => {
    if (text.trim().length < 8 || loading) return;
    onSubmit(text.trim());
  };

  return (
    <Card className={cn("overflow-hidden", compact ? "" : "shadow-pop")}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        <SectionLabel>Client request</SectionLabel>
        <span className="mono text-[10.5px] text-faint">{text.trim().length} characters</span>
      </div>
      <div className="p-4">
        <Textarea
          ref={ref}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
              e.preventDefault();
              submit();
            }
          }}
          rows={compact ? 3 : 5}
          placeholder={
            placeholder ??
            "Paste the message a client sent you, exactly as they wrote it.\n\nExample: “Build a modern e-commerce website with online payments, a simple admin dashboard and mobile support. I need it quickly.”"
          }
          className="min-h-[104px] bg-bg/60 text-[13.5px]"
          aria-label="Client request text"
        />

        {error ? (
          <p role="alert" className="mt-2 rounded-md border border-danger/30 bg-danger/10 px-2.5 py-1.5 text-xs text-danger">
            {error}
          </p>
        ) : null}

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button variant="primary" onClick={submit} loading={loading} disabled={text.trim().length < 8}>
            <Wand2 className="h-3.5 w-3.5" />
            {submitLabel}
            {!loading ? <ArrowRight className="h-3.5 w-3.5 opacity-70" /> : null}
          </Button>

          {onSample ? (
            <Button variant="ghost" onClick={onSample} loading={sampleLoading}>
              <Sparkles className="h-3.5 w-3.5" />
              Try a sample request
            </Button>
          ) : null}

          <span className="ml-auto hidden text-[11px] text-faint sm:block">
            <kbd className="mono rounded border border-line px-1 py-0.5">⌘</kbd>{" "}
            <kbd className="mono rounded border border-line px-1 py-0.5">↵</kbd> to analyse
          </span>
        </div>

        <div className="mt-3 border-t border-line/70 pt-2.5">
          <button
            onClick={() => setShowPrivacy((s) => !s)}
            className="text-[11px] text-faint underline decoration-line-strong underline-offset-2 hover:text-muted"
            type="button"
          >
            Privacy notice: what not to paste
          </button>
          {showPrivacy ? (
            <p className="mt-1.5 max-w-xl text-[11px] leading-relaxed text-muted">
              The request is sent to a language model to extract requirements, then stored in your anonymous
              workspace. Remove passwords, API keys and personal data first. The analysis is a draft for you to
              review — it never invents facts and flags anything it cannot support with a quotation.
            </p>
          ) : null}
        </div>
      </div>
    </Card>
  );
}

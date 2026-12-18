"use client";

import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  Check,
  ChevronDown,
  Copy,
  Search,
  ShieldQuestion,
  TriangleAlert,
  CircleDashed,
  Ban,
} from "lucide-react";
import { cn, copyText } from "@/lib/utils";
import type { Category } from "@/lib/types";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";

/* ----------------------------------------------------------- category badge */

const CATEGORY: Record<
  Category,
  {
    label: string;
    tone: "accent" | "warn" | "info" | "neutral" | "danger";
    icon: React.ElementType;
  }
> = {
  confirmed: { label: "Confirmed", tone: "accent", icon: Check },
  unclear: { label: "Unclear", tone: "warn", icon: ShieldQuestion },
  missing: { label: "Missing", tone: "danger", icon: CircleDashed },
  excluded: { label: "Out of scope", tone: "danger", icon: Ban },
};

export function CategoryBadge({
  category,
  count,
}: {
  category: Category;
  count?: number;
}) {
  const meta = CATEGORY[category];
  const Icon = meta.icon;
  return (
    <Badge tone={meta.tone}>
      <Icon className="h-3 w-3" aria-hidden />
      {meta.label}
      {typeof count === "number" ? (
        <span className="mono text-[12px] opacity-70">{count}</span>
      ) : null}
    </Badge>
  );
}

export function categoryMeta(c: Category) {
  return CATEGORY[c];
}

/* ------------------------------------------------------------- evidence quote */

export function Evidence({
  quote,
  className,
}: {
  quote: string;
  className?: string;
}) {
  if (!quote) return null;
  return (
    <span
      className={cn(
        "inline border-l-2 border-line-strong pl-2 text-[13px] italic leading-relaxed text-muted",
        className,
      )}
      title="Exact wording from the client message"
    >
      &ldquo;{quote}&rdquo;
    </span>
  );
}

/* --------------------------------------------------------------- expandable */

export function Expandable({
  open,
  onToggle,
  summary,
  children,
  className,
  tone,
  leading,
}: {
  open: boolean;
  onToggle: () => void;
  summary: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  tone?: "default" | "danger" | "warn";
  leading?: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "overflow-hidden rounded-xl border bg-surface transition-colors",
        tone === "danger"
          ? "border-danger/25"
          : tone === "warn"
            ? "border-warn/25"
            : "border-line",
        open && "border-line-strong",
        className,
      )}
    >
      <div className="flex items-start">
        {leading ? <div className="shrink-0 pl-3 pt-3.5">{leading}</div> : null}
        <button
          onClick={onToggle}
          aria-expanded={open}
          className="flex min-w-0 flex-1 items-start gap-3 p-3.5 text-left transition-colors hover:bg-raised/40"
        >
          <div className="min-w-0 flex-1">{summary}</div>
          <ChevronDown
            className={cn(
              "mt-0.5 h-4 w-4 shrink-0 text-faint transition-transform",
              open && "rotate-180",
            )}
            aria-hidden
          />
        </button>
      </div>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="detail"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="border-t border-line/70 px-4 py-4">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/* ----------------------------------------------------------------- copy */

export function CopyButton({
  text,
  review,
  label = "Copy",
  size = "sm",
  variant = "ghost",
  className,
}: {
  text: string;
  review?: (text: string) => Promise<string>;
  label?: string;
  size?: "sm" | "md";
  variant?: "ghost" | "secondary" | "outline";
  className?: string;
}) {
  const { push } = useToast();
  const [done, setDone] = React.useState(false);
  const [reviewing, setReviewing] = React.useState(false);

  return (
    <Button
      aria-label={label}
      variant={variant}
      size={size}
      className={className}
      loading={reviewing}
      disabled={!text.trim()}
      onClick={async (e) => {
        e.stopPropagation();
        let ok: boolean;
        if (review) {
          setReviewing(true);
          try {
            const approval = review(text);
            if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
              // Keep the clipboard write inside the click gesture. Its contents
              // only become available once the server has approved the text.
              const item = new ClipboardItem({
                "text/plain": approval.then((value) => new Blob([value], { type: "text/plain" })),
              });
              const write = navigator.clipboard.write([item]).then(() => true, () => false);
              await approval;
              ok = await write;
            } else {
              ok = await copyText(await approval);
            }
          } catch (error) {
            push({
              title: "Could not copy after review",
              description: error instanceof Error ? error.message : "Try the review again.",
              tone: "error",
            });
            return;
          } finally {
            setReviewing(false);
          }
        } else {
          ok = await copyText(text);
        }
        setDone(ok);
        push(
          ok
            ? {
                title:
                  label === "Copy" ? "Copied to clipboard" : `${label} copied`,
                tone: "success",
              }
            : {
                title: "Could not copy",
                description: "Your browser blocked clipboard access.",
                tone: "error",
              },
        );
        window.setTimeout(() => setDone(false), 1600);
      }}
    >
      {done ? (
        <Check className="h-3.5 w-3.5 text-accent" />
      ) : (
        <Copy className="h-3.5 w-3.5" />
      )}
      <span className="hidden sm:inline">{reviewing ? "Reviewing…" : done ? "Copied" : label}</span>
    </Button>
  );
}

/* ---------------------------------------------------------------- search */

export function SearchField({
  value,
  onChange,
  placeholder = "Search",
  className,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
}) {
  return (
    <div className={cn("relative", className)}>
      <Search
        className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-faint"
        aria-hidden
      />
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-10 pl-8 pr-8 text-sm"
        aria-label={placeholder}
      />
      {value ? (
        <button
          onClick={() => onChange("")}
          className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-faint hover:text-ink"
          aria-label="Clear search"
        >
          <span className="text-xs">×</span>
        </button>
      ) : null}
    </div>
  );
}

/* ----------------------------------------------------------------- empty */

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: {
  icon: React.ElementType;
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-xl border border-dashed border-line px-6 py-12 text-center",
        className,
      )}
    >
      <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-raised">
        <Icon className="h-4 w-4 text-faint" />
      </div>
      <p className="text-[14px] font-medium text-ink">{title}</p>
      <p className="mt-1 max-w-sm text-xs leading-relaxed text-muted">
        {description}
      </p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

/* ----------------------------------------------------------------- metric */

export function Metric({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
  tone?: "accent" | "warn" | "danger";
}) {
  return (
    <Card className="p-3.5">
      <p className="text-2xs uppercase tracking-[0.16em] text-faint">{label}</p>
      <p
        className={cn(
          "mono mt-1.5 text-[20px] leading-none tracking-tight text-ink",
          tone === "accent" && "text-accent",
          tone === "warn" && "text-warn",
          tone === "danger" && "text-danger",
        )}
      >
        {value}
      </p>
      {hint ? (
        <p className="mt-1.5 text-[12px] leading-snug text-faint">{hint}</p>
      ) : null}
    </Card>
  );
}

/* ------------------------------------------------------------ inline alert */

export function Alert({
  tone = "info",
  children,
  className,
}: {
  tone?: "info" | "warn" | "danger";
  children: React.ReactNode;
  className?: string;
}) {
  const styles = {
    info: "border-info/25 bg-info/[0.07] text-info",
    warn: "border-warn/30 bg-warn/[0.07] text-warn",
    danger: "border-danger/30 bg-danger/[0.07] text-danger",
  } as const;
  return (
    <div
      className={cn(
        "flex items-start gap-2 rounded-lg border p-2.5 text-xs leading-relaxed",
        styles[tone],
        className,
      )}
    >
      <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <div className="min-w-0 text-ink/85">{children}</div>
    </div>
  );
}

"use client";

import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { Loader2 } from "lucide-react";
import { WorkspaceTooltip } from "@/components/workspace-motion";
import { cn } from "@/lib/utils";

/* ------------------------------------------------------------------ button */

const buttonVariants = cva(
  "ui-button inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-all active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45 whitespace-nowrap",
  {
    variants: {
      variant: {
        primary: "primary-action",
        secondary:
          "border border-line bg-raised text-ink hover:border-line-strong hover:bg-raised/80",
        ghost: "text-muted hover:bg-raised hover:text-ink",
        outline:
          "border border-line text-ink hover:border-line-strong hover:bg-raised",
        danger:
          "border border-danger/30 bg-danger/10 text-danger hover:bg-danger/15",
        subtle: "bg-raised text-muted hover:text-ink",
      },
      size: {
        sm: "h-9 px-3 text-[13px]",
        md: "h-10 px-4 text-sm",
        lg: "h-10 px-4 text-sm",
        icon: "h-8 w-8",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export interface ButtonProps
  extends
    React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    { className, variant, size, loading, children, disabled, title, ...props },
    ref,
  ) => {
    const element = (
      <button
        ref={ref}
        className={cn(buttonVariants({ variant, size }), className)}
        disabled={disabled || loading}
        {...props}
      >
        {loading ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
        ) : null}
        {children}
      </button>
    );
    return title ? (
      <WorkspaceTooltip label={title}>{element}</WorkspaceTooltip>
    ) : (
      element
    );
  },
);
Button.displayName = "Button";

/* ------------------------------------------------------------------- badge */

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: "neutral" | "accent" | "warn" | "info" | "danger";
  className?: string;
}) {
  const tones = {
    neutral: "border-line bg-raised text-muted",
    accent: "border-accent/25 bg-accent/10 text-accent",
    warn: "border-warn/25 bg-warn/10 text-warn",
    info: "border-info/25 bg-info/10 text-info",
    danger: "border-danger/25 bg-danger/10 text-danger",
  } as const;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md border px-1.5 py-0.5 text-2xs font-medium uppercase tracking-[0.08em]",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/* ------------------------------------------------------------------- input */

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "h-9 w-full rounded-lg border border-line bg-panel px-3 text-[13px] text-ink placeholder:text-faint",
      "transition-colors focus:border-line-strong focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/60",
      className,
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full resize-y rounded-lg border border-line bg-panel p-3 text-[13px] leading-relaxed text-ink",
      "placeholder:text-faint transition-colors focus:border-line-strong focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/60",
      className,
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";

/* -------------------------------------------------------------------- card */

export function Card({
  children,
  className,
  as: Tag = "div",
}: {
  children: React.ReactNode;
  className?: string;
  as?: React.ElementType;
}) {
  return (
    <Tag
      className={cn(
        "rounded-xl border border-line bg-surface shadow-card",
        className,
      )}
    >
      {children}
    </Tag>
  );
}

export function SectionLabel({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <p
      className={cn(
        "text-2xs font-medium uppercase tracking-[0.16em] text-faint",
        className,
      )}
    >
      {children}
    </p>
  );
}

/* ---------------------------------------------------------------- skeleton */

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("relative overflow-hidden rounded-md bg-raised", className)}
    >
      <div className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-white/[0.06] to-transparent" />
    </div>
  );
}

/* ----------------------------------------------------------------- spinner */

export function Spinner({ className }: { className?: string }) {
  return (
    <Loader2
      className={cn("h-4 w-4 animate-spin text-muted", className)}
      aria-hidden
    />
  );
}

/* ---------------------------------------------------------------- progress */

export function Progress({
  value,
  className,
}: {
  value: number;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "h-1 w-full overflow-hidden rounded-full bg-raised",
        className,
      )}
    >
      <div
        className="h-full rounded-full bg-accent/70 transition-all duration-500"
        style={{ width: `${Math.min(100, Math.max(0, value))}%` }}
      />
    </div>
  );
}

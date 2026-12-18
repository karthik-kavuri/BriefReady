"use client";
import * as React from "react";



export function CountUp({ value }: { value: number }) {
  const [display, setDisplay] = React.useState(value);
  const previous = React.useRef(value);
  React.useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDisplay(value);
      previous.current = value;
      return;
    }
    const start = performance.now();
    const from = previous.current;
    let frame = 0;
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / 450);
      setDisplay(
        Math.round(from + (value - from) * (1 - Math.pow(1 - progress, 3))),
      );
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    previous.current = value;
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <>{display.toLocaleString("en-IN")}</>;
}

export function BudgetChart({
  essential,
  format,
  optional,
  budget,
  recommended,
}: {
  essential: number;
  format: (value: number) => string;
  optional: number;
  budget: number | null;
  recommended?: number;
}) {
  const maximum = Math.max(
    essential + optional,
    budget ?? 0,
    recommended ?? 0,
    1,
  );
  return (
    <div className="space-y-5" aria-label="Budget comparison">
      {[
        {
          label: "Current selection",
          amount: essential + optional,
          color: "#7190d9",
        },
        ...(recommended !== undefined
          ? [
              {
                label: "Recommended selection",
                amount: recommended,
                color: "#65a994",
              },
            ]
          : []),
        ...(budget !== null
          ? [{ label: "Client budget", amount: budget, color: "#b6a2d4" }]
          : []),
      ].map((row) => (
        <div key={row.label}>
          <div className="mb-2 flex items-center justify-between gap-3 text-sm">
            <span className="text-muted">{row.label}</span>
            <strong className="font-medium">{format(row.amount)}</strong>
          </div>
          <div className="h-3.5 overflow-hidden rounded-md bg-white/60">
            <div
              className="budget-bar"
              style={{
                width: `${(row.amount / maximum) * 100}%`,
                background: row.color,
              }}
            />
          </div>
        </div>
      ))}
      <div className="flex flex-wrap gap-4 text-xs text-muted">
        <span>Essential {format(essential)}</span>
        <span>Optional included {format(optional)}</span>
      </div>
    </div>
  );
}

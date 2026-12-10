"use client";
import * as React from "react";
import { useReducedMotion } from "motion/react";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import type { PricingFeature } from "@/lib/types";
import { inr, compactInr } from "@/lib/utils";
import { CountUp } from "@/components/workspace-charts";

export function ClarityRing({
  answered,
  open,
}: {
  answered: number;
  open: number;
}) {
  const reduced = useReducedMotion();
  const [selected, setSelected] = React.useState<number | null>(null);
  const data = [
    { name: "Answered", value: answered, color: "#68a787" },
    { name: "Awaiting a reply", value: open, color: "#e1b064" },
  ];
  const total = answered + open;
  const progress = total ? Math.round((answered / total) * 100) : 0;
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="relative h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <PieChart accessibilityLayer>
            <Pie
              data={
                total
                  ? data
                  : [{ name: "No questions", value: 1, color: "#e5e9f2" }]
              }
              dataKey="value"
              nameKey="name"
              innerRadius="74%"
              outerRadius="95%"
              paddingAngle={total ? 5 : 0}
              stroke="none"
              startAngle={90}
              endAngle={-270}
              isAnimationActive={!reduced}
              animationBegin={0}
              animationDuration={600}
              onMouseEnter={(_entry: unknown, index: number) =>
                setSelected(index)
              }
              onMouseLeave={() => setSelected(null)}
            >
              {(total
                ? data
                : [{ name: "No questions", color: "#e5e9f2" }]
              ).map((d, i) => (
                <Cell
                  key={d.name}
                  fill={d.color}
                  opacity={selected === null || selected === i ? 1 : 0.35}
                />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-[32px] font-semibold tracking-tight">
            <CountUp
              value={
                selected === null ? progress : (data[selected]?.value ?? 0)
              }
            />
            {selected === null ? "%" : ""}
          </span>
          <span className="max-w-24 text-center text-xs text-muted">
            {selected === null ? "questions resolved" : data[selected]?.name}
          </span>
        </div>
      </div>
      <div className="space-y-2">
        {data.map((d, i) => (
          <button
            key={d.name}
            onClick={() => setSelected(selected === i ? null : i)}
            onFocus={() => setSelected(i)}
            onBlur={() => setSelected(null)}
            aria-pressed={selected === i}
            className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm transition-colors hover:bg-raised"
          >
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ background: d.color }}
            />
            <span className="font-semibold">{d.value}</span>
            <span className="text-muted">{d.name.toLowerCase()}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function FeatureBreakdown({
  features,
  onSelect,
}: {
  features: PricingFeature[];
  onSelect: (id: string) => void;
}) {
  const reduced = useReducedMotion();
  const included = features.filter((f) => f.included);
  const essential = included
    .filter((f) => f.essential)
    .reduce((n, f) => n + f.price_paise, 0);
  const optional = included
    .filter((f) => !f.essential)
    .reduce((n, f) => n + f.price_paise, 0);
  const rows = included.map((f) => ({
    id: f.id,
    name: f.name,
    value: f.price_paise,
    color: f.essential ? "#63a7a3" : "#a792cf",
  }));
  if (!rows.length)
    return (
      <p className="py-8 text-sm text-muted">
        Include features to see the cost breakdown.
      </p>
    );
  return (
    <section className="bento-panel p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="section-heading">Where the estimate goes</h2>
        <div className="flex gap-4 text-xs text-muted">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#63a7a3]" />
            Essential {inr(essential)}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#a792cf]" />
            Optional {inr(optional)}
          </span>
        </div>
      </div>
      <div style={{ height: Math.min(420, Math.max(170, rows.length * 44)) }}>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart
            data={rows}
            layout="vertical"
            margin={{ left: 0, right: 16, top: 4, bottom: 4 }}
            accessibilityLayer
          >
            <CartesianGrid horizontal={false} stroke="#e9edf3" />
            <XAxis
              type="number"
              tickFormatter={(v) => compactInr(Number(v))}
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 11, fill: "#727b90" }}
            />
            <YAxis
              dataKey="name"
              type="category"
              width={120}
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 12, fill: "#526077" }}
            />
            <Tooltip
              cursor={{ fill: "#f0f3fa" }}
              formatter={(value) => [inr(Number(value)), "Estimate"]}
              contentStyle={{
                borderRadius: 12,
                border: "1px solid #e2e7f0",
                fontSize: 13,
              }}
            />
            <Bar
              dataKey="value"
              radius={[0, 6, 6, 0]}
              barSize={18}
              isAnimationActive={!reduced}
              animationDuration={450}
              onClick={(data) => {
                const row = data as unknown as { payload?: { id: string } };
                if (row.payload?.id) onSelect(row.payload.id);
              }}
            >
              {rows.map((r) => (
                <Cell key={r.id} fill={r.color} cursor="pointer" />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-xs text-muted">
        Select a bar to open its feature estimate.
      </p>
      <div className="sr-only">
        {rows.map((r) => (
          <button key={r.id} onClick={() => onSelect(r.id)}>
            {r.name} {inr(r.value)}
          </button>
        ))}
      </div>
    </section>
  );
}

"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import {
  Check,
  ChevronsDownUp,
  ChevronsUpDown,
  Coins,
  Plus,
  Sparkles,
  Trash2,
  Wallet,
} from "lucide-react";
import {
  BudgetChart,
  CountUp,
} from "@/components/workspace-charts";
import { api } from "@/lib/api";
import type { OptimizeResult, PricingFeature, Project } from "@/lib/types";
import { cn, inr } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  Input,
  SectionLabel,
} from "@/components/ui/primitives";
import { Alert, EmptyState, SearchField } from "@/components/bits";
import { useToast } from "@/components/ui/toast";

const FeatureBreakdown = dynamic(
  () => import("@/components/analytics-charts").then((m) => m.FeatureBreakdown),
  {
    ssr: false,
    loading: () => (
      <div
        className="h-56 animate-pulse rounded-2xl bg-raised"
        aria-label="Loading feature breakdown"
      />
    ),
  },
);

export function CostsTab({
  project,
  onChange,
}: {
  project: Project;
  onChange: (p: Project) => void;
}) {
  const { push } = useToast();
  const [budget, setBudget] = React.useState(
    project.budget_paise !== null
      ? String(Math.round(project.budget_paise / 100))
      : "",
  );
  const [query, setQuery] = React.useState("");
  const [open, setOpen] = React.useState<Record<string, boolean>>({});
  const [result, setResult] = React.useState<OptimizeResult | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [adding, setAdding] = React.useState(false);
  const [draft, setDraft] = React.useState({
    name: "",
    price_inr: "",
    essential: false,
  });

  const features = project.pricing.filter((f) => {
    const s = query.trim().toLowerCase();
    if (!s) return true;
    return [f.name, f.description, f.reason]
      .join(" ")
      .toLowerCase()
      .includes(s);
  });

  const refresh = async () => onChange(await api.getProject(project.id));

  const saveBudget = async () => {
    const value =
      budget.trim() === "" ? null : Number(budget.replace(/,/g, ""));
    if (value !== null && (!Number.isFinite(value) || value < 0)) {
      push({ title: "Enter a number for the budget", tone: "error" });
      return;
    }
    try {
      await api.setBudget(project.id, value);
      await refresh();
      setResult(null);
      push({
        title:
          value === null
            ? "Budget cleared"
            : `Budget set to ${inr(value * 100)}`,
        tone: "success",
      });
    } catch (e) {
      push({
        title: "Could not save budget",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    }
  };

  const optimise = async () => {
    setBusy(true);
    try {
      const res = await api.optimize(project.id);
      setResult(res);
      push({
        title: res.feasible ? "Recommendation ready" : "Cannot optimise yet",
        description: res.feasible
          ? "Review it before applying — nothing changes automatically."
          : res.reason,
        tone: res.feasible ? "success" : "info",
      });
    } catch (e) {
      push({
        title: "Optimiser failed",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setBusy(false);
    }
  };

  const applyRecommendation = async () => {
    if (!result?.feasible) return;
    setBusy(true);
    try {
      onChange(await api.applyOptimization(project.id, result.revision));
      setResult(null);
      push({
        title: "Recommendation applied",
        description:
          "Optional features were included or excluded to match the recommendation.",
        tone: "success",
      });
    } catch {
      push({ title: "Could not apply the recommendation", tone: "error" });
    } finally {
      setBusy(false);
    }
  };

  React.useEffect(() => {
    setResult(null);
  }, [project.pricing, project.budget_paise]);
  React.useEffect(() => {
    setBudget(
      project.budget_paise === null ? "" : String(project.budget_paise / 100),
    );
  }, [project.budget_paise]);
  const t = project.totals;
  const over = t.over_budget_paise ?? 0;

  return (
    <div className="space-y-4">
      <div className="money-summary grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Money label="Client budget" value={t.budget_paise} />
        <Money label="Included total" value={t.total_paise} tone="accent" />
        <Money label="Essential" value={t.essential_paise} />
        <Money
          label={over > 0 ? "Over budget" : "Remaining"}
          value={over > 0 ? -over : t.remaining_paise}
          tone={over > 0 ? "danger" : undefined}
        />
      </div>

      <Card className="bg-[#e6f1f0] p-6">
        <h2 className="section-heading mb-5">Make room for what matters.</h2>
        <BudgetChart
          essential={project.pricing
            .filter((f) => f.essential && f.included)
            .reduce((n, f) => n + f.price_paise, 0)}
          optional={project.pricing
            .filter((f) => !f.essential && f.included)
            .reduce((n, f) => n + f.price_paise, 0)}
          budget={t.budget_paise}
          recommended={
            result?.feasible ? result.optimized_total_paise : undefined
          }
        />
        <div className="mt-6 flex flex-wrap items-end gap-3">
          <div className="min-w-[180px] flex-1">
            <SectionLabel>Client budget (INR)</SectionLabel>
            <div className="mt-1.5 flex items-center gap-2">
              <Input
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && saveBudget()}
                placeholder="e.g. 35000"
                inputMode="numeric"
                className="mono max-w-[200px]"
                aria-label="Client budget in rupees"
              />
              <Button variant="secondary" onClick={saveBudget}>
                Save
              </Button>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              title="Reserve essential costs and maximize optional feature priority within the client budget."
              variant="primary"
              onClick={optimise}
              loading={busy}
            >
              <Sparkles className="h-3.5 w-3.5" /> Optimise budget
            </Button>
          </div>
          <p className="max-w-md text-[12px] leading-relaxed text-faint">
            The optimiser maximises the priority of selected optional features
            using 0/1 knapsack. Essential features are never removed, and
            nothing is applied without your approval.
          </p>
        </div>

        {over > 0 ? (
          <Alert tone="danger" className="mt-3">
            The included scope is {inr(over)} over the {inr(t.budget_paise)}{" "}
            budget. Exclude optional features or renegotiate the scope —
            essential features stay in.
          </Alert>
        ) : null}
      </Card>

      <FeatureBreakdown
        features={project.pricing}
        onSelect={(id) => {
          setOpen((o) => ({ ...o, [id]: true }));
          requestAnimationFrame(() =>
            document.getElementById(`pricing-${id}`)?.scrollIntoView({
              behavior: window.matchMedia(
                "(prefers-reduced-motion: reduce)",
              ).matches
                ? "instant"
                : "smooth",
              block: "center",
            }),
          );
        }}
      />

      {result ? (
        <Card
          className={cn(
            "p-4",
            result.feasible ? "border-accent/25" : "border-warn/30",
          )}
        >
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={result.feasible ? "accent" : "warn"}>
              {result.feasible ? "Recommendation" : "Not feasible"}
            </Badge>
            <p className="text-[13px] text-ink">{result.reason}</p>
            <span className="ml-auto mono text-[12px] text-faint">
              capacity {inr(result.capacity_paise)}
            </span>
          </div>

          {result.feasible ? (
            <>
              <div className="mt-3 grid gap-2 sm:grid-cols-3">
                <div className="rounded-lg border border-line bg-bg/40 p-2.5">
                  <p className="text-[12px] uppercase tracking-wider text-faint">
                    Optimised total
                  </p>
                  <p className="mono mt-1 text-[15px] text-ink">
                    {inr(result.optimized_total_paise)}
                  </p>
                </div>
                <div className="rounded-lg border border-line bg-bg/40 p-2.5">
                  <p className="text-[12px] uppercase tracking-wider text-faint">
                    Savings vs current
                  </p>
                  <p className="mono mt-1 text-[15px] text-accent">
                    {inr(result.savings_paise)}
                  </p>
                </div>
                <div className="rounded-lg border border-line bg-bg/40 p-2.5">
                  <p className="text-[12px] uppercase tracking-wider text-faint">
                    Left in budget
                  </p>
                  <p className="mono mt-1 text-[15px] text-ink">
                    {inr(result.remaining_paise)}
                  </p>
                </div>
              </div>

              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <div>
                  <p className="text-[12px] uppercase tracking-wider text-faint">
                    Selected
                  </p>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {result.selected.length ? (
                      result.selected.map((n) => (
                        <Badge key={n} tone="accent">
                          <Check className="h-3 w-3" /> {n}
                        </Badge>
                      ))
                    ) : (
                      <span className="text-[12px] text-faint">
                        No optional features fit.
                      </span>
                    )}
                  </div>
                </div>
                <div>
                  <p className="text-[12px] uppercase tracking-wider text-faint">
                    Deferred
                  </p>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {result.deferred.length ? (
                      result.deferred.map((n) => <Badge key={n}>{n}</Badge>)
                    ) : (
                      <span className="text-[12px] text-faint">
                        Nothing deferred.
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {result.notes.length ? (
                <p className="mt-2 text-[12px] text-faint">
                  {result.notes.join(" ")}
                </p>
              ) : null}
              {result.dependency_adjustments.length ? (
                <ul className="mt-1.5 space-y-0.5">
                  {result.dependency_adjustments.map((n) => (
                    <li key={n} className="text-[12px] text-warn">
                      • {n}
                    </li>
                  ))}
                </ul>
              ) : null}

              <div className="mt-3 flex items-center gap-2">
                <Button
                  variant="secondary"
                  onClick={applyRecommendation}
                  loading={busy}
                >
                  Apply this selection
                </Button>
                <span className="text-[12px] text-faint">
                  Updates included/excluded flags only.
                </span>
              </div>
            </>
          ) : (
            <p className="mt-2 text-[12px] leading-relaxed text-muted">
              Essential features cost {inr(result.essential_total_paise)}{" "}
              against a budget of {inr(project.totals.budget_paise)}.
              Renegotiate the budget or the scope before optimising.
            </p>
          )}
        </Card>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-2">
          <Wallet className="h-3.5 w-3.5 text-faint" />
          <h3 className="text-[13px] font-medium text-ink">
            Feature estimates
          </h3>
          <span className="mono text-[12px] text-faint">
            {project.pricing.length}
          </span>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          <SearchField
            value={query}
            onChange={setQuery}
            placeholder="Search features"
            className="w-44"
          />
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setAdding((a) => !a)}
          >
            <Plus className="h-3.5 w-3.5" /> Add feature
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              const next: Record<string, boolean> = {};
              features.forEach((f) => (next[f.id] = true));
              setOpen(next);
            }}
          >
            <ChevronsUpDown className="h-3.5 w-3.5" />
            <span className="sr-only">Expand all features</span>
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setOpen({})}>
            <ChevronsDownUp className="h-3.5 w-3.5" />
            <span className="sr-only">Collapse all features</span>
          </Button>
        </div>
      </div>

      {adding ? (
        <Card className="p-3">
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[180px] flex-1">
              <label className="mb-1 block text-[12px] uppercase tracking-wider text-faint">
                Feature
              </label>
              <Input
                aria-label="New feature name"
                autoFocus
                value={draft.name}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, name: e.target.value }))
                }
                placeholder="e.g. Invoice generation"
              />
            </div>
            <div className="w-[130px]">
              <label className="mb-1 block text-[12px] uppercase tracking-wider text-faint">
                Price (INR)
              </label>
              <Input
                aria-label="New feature price in rupees"
                value={draft.price_inr}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, price_inr: e.target.value }))
                }
                placeholder="5000"
                inputMode="numeric"
                className="mono"
              />
            </div>
            <label className="flex h-9 items-center gap-2 text-[13px] text-muted">
              <input
                type="checkbox"
                checked={draft.essential}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, essential: e.target.checked }))
                }
                className="h-3.5 w-3.5 rounded border-line bg-panel accent-[rgb(var(--accent))]"
              />
              Essential
            </label>
            <Button
              variant="primary"
              disabled={!draft.name.trim()}
              onClick={async () => {
                try {
                  await api.addPricing(project.id, {
                    name: draft.name.trim(),
                    price_inr: Number(draft.price_inr.replace(/,/g, "") || 0),
                    essential: draft.essential,
                    priority: 3,
                  });
                  await refresh();
                  setDraft({ name: "", price_inr: "", essential: false });
                  setAdding(false);
                  push({ title: "Feature added", tone: "success" });
                } catch (e) {
                  push({
                    title: "Could not add feature",
                    description: e instanceof Error ? e.message : "",
                    tone: "error",
                  });
                }
              }}
            >
              Add
            </Button>
          </div>
        </Card>
      ) : null}

      {features.length === 0 ? (
        <EmptyState
          icon={Coins}
          title={query ? "No features match" : "No estimates yet"}
          description={
            query
              ? "Try a different term."
              : "Analyse a request to generate estimate rows, or add a feature yourself."
          }
        />
      ) : (
        <div className="space-y-1.5">
          {features.map((f) => (
            <FeatureRow
              key={f.id}
              feature={f}
              open={!!open[f.id]}
              onToggle={() => setOpen((o) => ({ ...o, [f.id]: !o[f.id] }))}
              projectId={project.id}
              onDone={onChange}
            />
          ))}
        </div>
      )}

      <p className="text-[12px] leading-relaxed text-faint">
        Estimates are yours to edit, not market quotes. Removing work that has
        already been delivered may not reduce an agreed fee. Nothing here
        changes a confirmed requirement.
      </p>
    </div>
  );
}

function Money({
  label,
  value,
  tone,
}: {
  label: string;
  value: number | null;
  tone?: "accent" | "danger";
}) {
  return (
    <Card className="p-3.5">
      <p className="text-2xs uppercase tracking-[0.16em] text-faint">{label}</p>
      <p
        className={cn(
          "mt-3 text-[22px] sm:text-[28px] font-semibold tracking-tight tabular-nums",
          tone === "accent" && "text-accent",
          tone === "danger" && "text-danger",
          !tone && "text-ink",
        )}
      >
        {value === null ? (
          "—"
        ) : (
          <>
            <span className="sr-only">{inr(Math.abs(value))}</span>
            <span aria-hidden="true">
              ₹<CountUp value={Math.round(Math.abs(value) / 100)} />
            </span>
          </>
        )}
      </p>
      {value !== null && value < 0 ? (
        <p className="mt-1 text-[12px] text-danger">above budget</p>
      ) : null}
    </Card>
  );
}

function FeatureRow({
  feature,
  open,
  onToggle,
  projectId,
  onDone,
}: {
  feature: PricingFeature;
  open: boolean;
  onToggle: () => void;
  projectId: string;
  onDone: (p: Project) => void;
}) {
  const { push } = useToast();
  const [price, setPrice] = React.useState(String(feature.price_inr));
  const [saving, setSaving] = React.useState(false);

  React.useEffect(
    () => setPrice(String(feature.price_inr)),
    [feature.price_inr],
  );
  const patch = async (payload: Record<string, unknown>, message: string) => {
    setSaving(true);
    try {
      await api.updatePricing(feature.id, payload);
      onDone(await api.getProject(projectId));
      push({ title: message, tone: "success" });
    } catch (e) {
      push({
        title: "Could not update",
        description: e instanceof Error ? e.message : "",
        tone: "error",
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      id={`pricing-${feature.id}`}
      className={cn(
        "overflow-hidden rounded-xl border bg-surface transition-colors",
        open ? "border-line-strong" : "border-line",
        !feature.included && "opacity-70",
      )}
    >
      <button
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center gap-3 p-3 text-left hover:bg-raised/30"
      >
        <span
          className={cn(
            "flex h-4 w-4 shrink-0 items-center justify-center rounded border",
            feature.included
              ? "border-accent/40 bg-accent/15"
              : "border-line bg-bg",
          )}
          aria-hidden
        >
          {feature.included ? (
            <Check className="h-2.5 w-2.5 text-accent" />
          ) : null}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[14px] font-medium text-ink">
              {feature.name}
            </span>
            <Badge tone={feature.essential ? "neutral" : "info"}>
              {feature.essential ? "Essential" : "Optional"}
            </Badge>
            {feature.origin === "manual" ? <Badge>Manual</Badge> : null}
          </div>
          {!open ? (
            <p className="mt-0.5 truncate text-[12px] text-faint">
              {feature.description}
            </p>
          ) : null}
        </div>
        <span className="mono shrink-0 text-[14px] text-ink">
          {inr(feature.price_paise)}
        </span>
        <ChevronsUpDown className="h-3.5 w-3.5 shrink-0 text-faint" />
      </button>

      {open ? (
        <div className="animate-fade-in space-y-3 border-t border-line/70 p-3">
          <p className="text-[13px] leading-relaxed text-muted">
            {feature.description}
          </p>
          <p className="text-[12px] leading-relaxed text-faint">
            {feature.reason}
          </p>

          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-[12px] uppercase tracking-wider text-faint">
                Price (INR)
              </label>
              <div className="flex items-center gap-1.5">
                <Input
                  aria-label={`Price for ${feature.name} in rupees`}
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                  className="mono h-8 text-xs"
                  inputMode="numeric"
                />
                <Button
                  size="sm"
                  variant="secondary"
                  loading={saving}
                  onClick={() =>
                    patch(
                      { price_inr: Number(price.replace(/,/g, "") || 0) },
                      "Price updated",
                    )
                  }
                >
                  Save
                </Button>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-[12px] uppercase tracking-wider text-faint">
                Priority
              </label>
              <div className="flex items-center gap-1">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    onClick={() => patch({ priority: n }, `Priority ${n}`)}
                    className={cn(
                      "h-7 flex-1 rounded border text-[12px] transition-colors",
                      feature.priority === n
                        ? "border-accent/40 bg-accent/10 text-accent"
                        : "border-line text-faint hover:border-line-strong",
                    )}
                    aria-pressed={feature.priority === n}
                  >
                    {n}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              size="sm"
              variant={feature.included ? "secondary" : "primary"}
              disabled={feature.essential || saving}
              onClick={() =>
                patch(
                  { included: !feature.included },
                  feature.included
                    ? "Excluded from scope"
                    : "Included in scope",
                )
              }
            >
              {feature.included ? "Exclude" : "Include"}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() =>
                patch(
                  { essential: !feature.essential },
                  feature.essential ? "Marked optional" : "Marked essential",
                )
              }
            >
              {feature.essential ? "Make optional" : "Make essential"}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={async () => {
                await api.deletePricing(feature.id);
                onDone(await api.getProject(projectId));
                push({ title: "Feature removed", tone: "info" });
              }}
            >
              <Trash2 className="h-3 w-3" /> Remove
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

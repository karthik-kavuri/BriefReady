"""0/1 Knapsack budget optimiser.

Money is handled as integers (paise). The DP runs over the *priority value*
dimension rather than the capacity dimension, because priority is small
(max 5 per feature) while a budget can be millions of paise. That keeps memory
at O(n * max_value) instead of O(capacity).
"""
from __future__ import annotations

from app.services.currency import format_amount

from dataclasses import dataclass, field

MAX_FEATURES = 60
MIN_PRIORITY, MAX_PRIORITY = 1, 5


@dataclass(frozen=True)
class Item:
    """An optional feature. ``cost`` is in paise and must be >= 0."""

    name: str
    cost: int
    value: int

    def validate(self) -> None:
        if self.cost < 0:
            raise ValueError(f"negative cost for {self.name!r}")
        if not (MIN_PRIORITY <= self.value <= MAX_PRIORITY):
            raise ValueError(f"priority for {self.name!r} must be {MIN_PRIORITY}..{MAX_PRIORITY}")


@dataclass
class OptimizationResult:
    feasible: bool
    selected: list[str] = field(default_factory=list)
    deferred: list[str] = field(default_factory=list)
    essential_total: int = 0
    selected_optional_total: int = 0
    optimized_total: int = 0
    remaining: int = 0
    savings: int = 0
    capacity: int = 0
    reason: str = ""
    notes: list[str] = field(default_factory=list)
    dependency_adjustments: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "feasible": self.feasible,
            "selected": self.selected,
            "deferred": self.deferred,
            "essential_total_paise": self.essential_total,
            "selected_optional_total_paise": self.selected_optional_total,
            "optimized_total_paise": self.optimized_total,
            "remaining_paise": self.remaining,
            "savings_paise": self.savings,
            "capacity_paise": self.capacity,
            "reason": self.reason,
            "notes": self.notes,
            "dependency_adjustments": self.dependency_adjustments,
        }


def optimize(
    essential_total: int,
    budget: int | None,
    optional: list[Item],
    current_total: int | None = None,
    dependencies: dict[str, list[str]] | None = None,
    currency: str = "INR",
) -> OptimizationResult:
    """Select optional features that maximise total priority within budget.

    Combination order (deterministic):
      1. highest total priority value
      2. then lowest total cost
      3. then fewest features
      4. then alphabetical by joined feature names
    """
    for item in optional:
        item.validate()
    if len(optional) > MAX_FEATURES:
        raise ValueError(f"at most {MAX_FEATURES} optional features are supported")

    essential_total = max(0, int(essential_total))
    # Stable input order makes the DP and its tie-breaking independent of the
    # order the features happen to arrive in.
    optional = sorted(optional, key=lambda i: i.name)
    names = [i.name for i in optional]
    if len(set(names)) != len(names):
        raise ValueError("duplicate feature names are not allowed")

    if budget is None:
        return OptimizationResult(
            feasible=False,
            essential_total=essential_total,
            optimized_total=essential_total + sum(i.cost for i in optional),
            capacity=0,
            reason="No client budget has been confirmed, so no optimisation can be run.",
            notes=["Add or confirm a budget in Cost Estimation, then optimise again."],
        )

    budget = max(0, int(budget))
    if budget <= 0 and not (essential_total == 0 and any(i.cost == 0 for i in optional)):
        return OptimizationResult(
            feasible=False,
            essential_total=essential_total,
            optimized_total=essential_total,
            capacity=0,
            reason="The budget is zero, so nothing can be selected.",
        )

    if essential_total > budget:
        return OptimizationResult(
            feasible=False,
            essential_total=essential_total,
            optimized_total=essential_total,
            capacity=budget,
            reason=(
                f"Essential features already cost {format_amount(essential_total, currency)} against a budget of "
                f"{format_amount(budget, currency)}. Scope or budget must be renegotiated."
            ),
            notes=["Essential features are never removed automatically."],
        )

    capacity = budget - essential_total
    all_optional_total = essential_total + sum(i.cost for i in optional)

    # ---- DP over value -------------------------------------------------
    max_value = sum(i.value for i in optional)
    INF = 1 << 62
    best_cost = [INF] * (max_value + 1)
    best_mask = [0] * (max_value + 1)
    best_cost[0] = 0

    def tie_key(mask: int):
        return (mask.bit_count(), tuple(names[i] for i in range(len(names)) if mask >> i & 1))

    for idx, item in enumerate(optional):
        if item.cost > capacity:
            continue
        bit = 1 << idx
        for v in range(max_value - item.value, -1, -1):
            if best_cost[v] == INF:
                continue
            nv = v + item.value
            nc = best_cost[v] + item.cost
            candidate_mask = best_mask[v] | bit
            if nc < best_cost[nv] or (nc == best_cost[nv] and tie_key(candidate_mask) < tie_key(best_mask[nv])):
                best_cost[nv] = nc
                best_mask[nv] = candidate_mask

    candidates = [(v, best_cost[v], best_mask[v]) for v in range(max_value + 1) if best_cost[v] <= capacity]
    if not candidates:
        v, cost, mask = 0, 0, 0
    else:
        # max value, then min cost, then fewest features, then alphabetical
        def key(c):
            val, cst, msk = c
            chosen = [names[i] for i in range(len(optional)) if msk >> i & 1]
            return (-val, cst, len(chosen), ",".join(sorted(chosen)))

        v, cost, mask = sorted(candidates, key=key)[0]

    selected_idx = [i for i in range(len(optional)) if mask >> i & 1]
    selected = [optional[i].name for i in selected_idx]

    # ---- dependency validation (an extension, not plain 0/1 knapsack) --
    adjustments: list[str] = []
    notes: list[str] = []
    if dependencies:
        changed = True
        guard = 0
        while changed and guard < MAX_FEATURES + 1:
            changed = False
            guard += 1
            for name in list(selected):
                for dep in dependencies.get(name, []):
                    if dep in selected:
                        continue
                    dep_item = next((i for i in optional if i.name == dep), None)
                    if dep_item and cost + dep_item.cost <= capacity:
                        selected.append(dep)
                        cost += dep_item.cost
                        adjustments.append(f"Added {dep} because {name} requires it.")
                        changed = True
                    else:
                        selected.remove(name)
                        cost -= next(i.cost for i in optional if i.name == name)
                        adjustments.append(f"Deferred {name} because its dependency {dep} does not fit the budget.")
                        changed = True
                        break
        # A long chain or cycle must never leave a selected item with an
        # unsatisfied prerequisite when the adjustment pass stops.
        while True:
            invalid = [name for name in selected if any(dep not in selected for dep in dependencies.get(name, []))]
            if not invalid:
                break
            for name in invalid:
                selected.remove(name)
                adjustments.append(f"Deferred {name} because a prerequisite remains unavailable.")
        v = sum(next(i.value for i in optional if i.name == s) for s in selected)
        notes.append("Dependencies were checked after optimisation, not inside the knapsack DP.")

    selected_set = set(selected)
    deferred = [i.name for i in optional if i.name not in selected_set]
    selected_optional_total = sum(i.cost for i in optional if i.name in selected_set)
    optimized_total = essential_total + selected_optional_total
    remaining = budget - optimized_total
    savings = (current_total - optimized_total) if current_total is not None else (all_optional_total - optimized_total)
    savings = max(0, savings)

    reason = (
        f"Keep all essential features ({format_amount(essential_total, currency)}) and "
        f"{'select ' + ', '.join(selected) if selected else 'no optional features'}. "
        f"Total {format_amount(optimized_total, currency)} of {format_amount(budget, currency)}, leaving {format_amount(remaining, currency)}."
    )
    if deferred:
        reason += f" Deferred: {', '.join(deferred)}."

    return OptimizationResult(
        feasible=True,
        selected=selected,
        deferred=deferred,
        essential_total=essential_total,
        selected_optional_total=selected_optional_total,
        optimized_total=optimized_total,
        remaining=remaining,
        savings=savings,
        capacity=capacity,
        reason=reason,
        notes=notes,
        dependency_adjustments=adjustments,
    )

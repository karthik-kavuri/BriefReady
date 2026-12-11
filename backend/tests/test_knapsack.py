import pytest

from app.services.knapsack import Item, optimize


def test_all_features_fit():
    r = optimize(0, 10_000, [Item("A", 1_000, 3), Item("B", 2_000, 4)])
    assert r.feasible and set(r.selected) == {"A", "B"} and r.remaining == 7_000


def test_priority_beats_raw_count():
    # Both do not fit, so the higher-priority single feature must win.
    r = optimize(0, 9_500, [Item("small", 1_000, 1), Item("big", 9_000, 5)])
    assert r.selected == ["big"]


def test_deterministic_tie_break_lowest_cost():
    # Equal value and equal count: the cheaper option wins.
    r = optimize(0, 5_000, [Item("dear", 4_000, 3), Item("cheap", 2_000, 3)])
    assert r.selected == ["cheap"]


def test_tie_break_alphabetical_for_identical_items():
    # Only one fits and they are identical, so order of input must not matter.
    a = optimize(0, 1_000, [Item("beta", 1_000, 2), Item("alpha", 1_000, 2)])
    b = optimize(0, 1_000, [Item("alpha", 1_000, 2), Item("beta", 1_000, 2)])
    assert a.selected == b.selected == ["alpha"]


def test_essential_over_budget_is_infeasible_and_not_removed():
    r = optimize(50_000, 40_000, [Item("A", 1_000, 5)])
    assert not r.feasible
    assert "renegotiated" in r.reason
    assert r.essential_total == 50_000


def test_missing_budget():
    r = optimize(1_000, None, [Item("A", 1_000, 3)])
    assert not r.feasible and r.capacity == 0
    assert "budget" in r.reason.lower()


def test_zero_budget():
    r = optimize(0, 0, [Item("A", 1_000, 3)])
    assert not r.feasible and r.selected == []


def test_negative_price_rejected():
    with pytest.raises(ValueError):
        optimize(0, 1_000, [Item("A", -1, 3)])


def test_priority_out_of_range_rejected():
    with pytest.raises(ValueError):
        optimize(0, 1_000, [Item("A", 100, 9)])


def test_no_options_selected_when_none_fit():
    r = optimize(0, 500, [Item("A", 1_000, 5)])
    assert r.feasible and r.selected == [] and r.remaining == 500


def test_savings_against_current_total():
    r = optimize(23_000, 35_000, [Item("login", 2_000, 5)], current_total=40_000)
    assert r.optimized_total == 25_000 and r.savings == 15_000


def test_dependency_extension_is_reported():
    r = optimize(
        0, 10_000,
        [Item("checkout", 9_000, 5), Item("payments", 3_000, 4)],
        dependencies={"checkout": ["payments"]},
    )
    # checkout requires payments, and both do not fit: checkout must be deferred.
    assert "checkout" not in r.selected
    assert r.dependency_adjustments
    assert any("not inside the knapsack" in n for n in r.notes)


def test_zero_cost_feature_is_selectable():
    r = optimize(0, 1_000, [Item("free", 0, 5)])
    assert r.selected == ["free"]


def test_zero_budget_selects_zero_cost_optional_features():
    r = optimize(0, 0, [Item("Free SSL", 0, 4), Item("Paid chat", 1_000, 5)])
    assert r.feasible is True
    assert r.selected == ["Free SSL"]
    assert r.deferred == ["Paid chat"]
    assert r.optimized_total == 0
    assert r.remaining == 0


def test_long_dependency_chain_never_leaves_unmet_prerequisites():
    items=[Item(f'F{i:02}',0,1) for i in range(40)]
    deps={f'F{i:02}':[f'F{i+1:02}'] for i in range(40)}
    result=optimize(0,100,items,dependencies=deps)
    assert result.selected==[]

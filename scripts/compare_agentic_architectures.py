"""Compare two outputs from scripts/bench_agentic_architectures.py.

Prints per-case API-call counts, elapsed milliseconds and whether the normalized
user-visible output is identical. Exits 1 when an output differs or a case is
missing, so the command can be used as a release gate.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

CASES = ("bakery", "clothing", "restaurant", "reply")


def payload(entry: dict) -> dict:
    return entry.get("snapshot") or entry.get("project") or {}


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: compare_agentic_architectures.py NEW.json BASELINE.json")
    new = json.loads(Path(sys.argv[1]).read_text())
    base = json.loads(Path(sys.argv[2]).read_text())
    ok = True
    new_calls = base_calls = 0
    new_ms = base_ms = 0.0
    print(f"{'case':10} {'new calls':>9} {'base calls':>10} {'new ms':>8} {'base ms':>8}  output")
    for case in CASES:
        if case not in new or case not in base:
            print(f"{case:10} MISSING")
            ok = False
            continue
        n, b = new[case], base[case]
        same = payload(n) == payload(b)
        ok = ok and same
        new_calls += len(n.get("calls", []))
        base_calls += len(b.get("calls", []))
        new_ms += float(n.get("elapsed_ms") or 0)
        base_ms += float(b.get("elapsed_ms") or 0)
        print(
            f"{case:10} {len(n.get('calls', [])):>9} {len(b.get('calls', [])):>10} "
            f"{float(n.get('elapsed_ms') or 0):>8.1f} {float(b.get('elapsed_ms') or 0):>8.1f}  "
            f"{'identical' if same else 'DIFFERENT'}"
        )
    print(
        f"{'total':10} {new_calls:>9} {base_calls:>10} {new_ms:>8.1f} {base_ms:>8.1f}  "
        f"calls {new_calls - base_calls:+d}, ms {new_ms - base_ms:+.1f}"
    )
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

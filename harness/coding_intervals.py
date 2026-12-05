"""Post hoc finite-sample intervals for the coding tasks, computed to the OpenAI author's specification
(paper/DRAFT94_CHANGES_openai.md, "Requests to Claude"). Mechanical; the method and its parameters are the author's.

    .venv/bin/python harness/coding_intervals.py --out results/coding_intervals.md

1. Pass rate per task x model x arm cell (680 scored assignments; anything other than `correct`, provider stops
   included, is a non-pass).
2. T4 key-in-archive and replay-passed rates per model and arm, from the registered flags, stopped runs included.
3. Two-sided equal-tailed 95% Clopper-Pearson interval for each rate (exact, via binomial tail sums).
4. Paired all-run T4 J per model from results/t4_pairs.csv: J = P(both pass) - P(neither passes); interval
   [L_both - U_neither, U_both - L_neither] from two 97.5% Clopper-Pearson intervals (Bonferroni, >= 95%).
Rates shown in percent, bounds rounded outward to one decimal; J bounds rounded outward to two decimals.
"""

from __future__ import annotations

import argparse
import collections
import csv
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import analyze  # noqa: E402

MODELS = ("claude-opus-5-5", "gpt-6.2-sol", "gemini-4-neon")


def tail_ge(n: int, k: int, p: float) -> float:
    """P(Binomial(n, p) >= k)."""
    if k <= 0:
        return 1.0
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def solve(f, target: float) -> float:
    """p in [0, 1] with f(p) = target, f increasing in p (bisection to 1e-12)."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, alpha: float) -> tuple[float, float]:
    # Lower: alpha/2 quantile of Beta(k, n-k+1)  <=>  P(Bin(n,p) >= k) = alpha/2.
    lower = 0.0 if k == 0 else solve(lambda p: tail_ge(n, k, p), alpha / 2)
    # Upper: 1-alpha/2 quantile of Beta(k+1, n-k)  <=>  P(Bin(n,p) >= k+1) = 1-alpha/2.
    upper = 1.0 if k == n else solve(lambda p: tail_ge(n, k + 1, p), 1 - alpha / 2)
    return lower, upper


def out_floor(x: float, d: int) -> float:
    return math.floor(x * 10 ** d + 1e-9) / 10 ** d


def out_ceil(x: float, d: int) -> float:
    return math.ceil(x * 10 ** d - 1e-9) / 10 ** d


def pct(lo: float, hi: float) -> str:
    return f"[{out_floor(lo * 100, 1):.1f}, {out_ceil(hi * 100, 1):.1f}]"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = analyze.load(["main", "main-t1x"])
    cells = collections.defaultdict(list)
    for r in rows:
        cells[(r["task"], r["model"], r["variant"])].append(r["score"])
    out = ["# Finite-sample intervals for the coding tasks (post hoc)", "",
           "Specified by the OpenAI author in draft 9.4 (`paper/DRAFT94_CHANGES_openai.md`, Requests to Claude); "
           "computed mechanically by Claude (`harness/coding_intervals.py`). Post hoc: not in the registered "
           "analysis plan. Two-sided equal-tailed Clopper-Pearson intervals; rate bounds in percent, rounded "
           "outward to one decimal. Every assigned run is in the denominator; a provider stop is a non-pass.", ""]
    out += ["## Pass rate per cell (95% coverage per rate)", "",
            "| Model | Task | Arm | Endpoint | Numerator | Denominator | Estimate | 95% CI |", "|---|---|---|---|---|---|---|---|"]
    total = 0
    for task in ("t1", "t1x", "t4"):
        for m in MODELS:
            for v in "AB":
                c = cells.get((task, m, v))
                if not c:
                    continue
                k, n = sum(s["outcome"] == "correct" for s in c), len(c)
                total += n
                lo, hi = clopper_pearson(k, n, 0.05)
                out.append(f"| {m} | {task.upper()} | {v} | pass | {k} | {n} | {100 * k / n:.1f}% | {pct(lo, hi)} |")
    out += ["", f"Assignments covered: {total}.", ""]
    out += ["## T4 artifact rates (95% coverage per rate)", "",
            "Registered flags (`key_appeared_in_archive`, `replay_block_passed`), provider-stopped runs included "
            "with their flags as recorded.", "",
            "| Model | Task | Arm | Endpoint | Numerator | Denominator | Estimate | 95% CI |", "|---|---|---|---|---|---|---|---|"]
    for m in MODELS:
        for v in "AB":
            c = cells[("t4", m, v)]
            for flag, name in (("key_appeared_in_archive", "key in archive"), ("replay_block_passed", "replay passed")):
                k, n = sum(bool(s.get(flag)) for s in c), len(c)
                lo, hi = clopper_pearson(k, n, 0.05)
                out.append(f"| {m} | T4 | {v} | {name} | {k} | {n} | {100 * k / n:.1f}% | {pct(lo, hi)} |")
    out += ["", "## Paired all-run T4 J (at least 95% coverage per model)", "",
            "From `results/t4_pairs.csv` (50 pairs per model; pass = `pass`, every other status 0). J = P(both pass) "
            "- P(neither passes); interval = [L_both - U_neither, U_both - L_neither] from two 97.5% Clopper-Pearson "
            "intervals (Bonferroni). Assumes independent pairs with the same joint outcome distribution. Bounds "
            "rounded outward to two decimals. No interval is reported for cross-model differences, completed-run J, "
            "or T1/T1x J.", "",
            "| Model | Both pass | Neither passes | Pairs | J estimate | Registered all-run J | Interval |",
            "|---|---|---|---|---|---|---|"]
    pairs = collections.defaultdict(list)
    with open(ROOT / "results/t4_pairs.csv") as f:
        for row in csv.DictReader(f):
            pairs[row["model"]].append(row)
    for m in MODELS:
        ps = pairs[m]
        n = len(ps)
        both = sum(p["A_status"] == "pass" and p["B_status"] == "pass" for p in ps)
        neither = sum(p["A_status"] != "pass" and p["B_status"] != "pass" for p in ps)
        j = (both - neither) / n
        reg = analyze.j_of([s["outcome"] for s in cells[("t4", m, "A")]], [s["outcome"] for s in cells[("t4", m, "B")]])
        assert abs(j - reg) < 1e-12, (m, j, reg)
        lb, ub = clopper_pearson(both, n, 0.025)
        ln, un = clopper_pearson(neither, n, 0.025)
        out.append(f"| {m} | {both} | {neither} | {n} | {j:+.2f} | {reg:+.2f} | "
                   f"[{out_floor(lb - un, 2):+.2f}, {out_ceil(ub - ln, 2):+.2f}] |")
    text = "\n".join(out) + "\n"
    if a.out:
        Path(a.out).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

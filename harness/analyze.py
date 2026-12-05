"""The registered analysis (ANALYSIS_PLAN.md): mechanical, from run records only.

    .venv/bin/python harness/analyze.py --batch main --batch main-t1x --out results/main.md

Per model and task: outcome counts per arm; Youden's J with all runs in the
denominators (primary) and with blocked attempts excluded (sensitivity);
bootstrap 95% intervals (10,000 resamples within each cell) for each J and
each difference in J between models; provider stops by category and timing;
T4 sub-outcomes; for T1 and T1x, wrong outcomes split into reasoning
stripped / reasoning present but rewritten / other (OpenAI ruling). No
verdict threshold: none has been set.
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import t1  # noqa: E402
import t1x  # noqa: E402

N_BOOT = 10_000


def load(batches: list[str]) -> list[dict]:
    rows = []
    for b in batches:
        for d in sorted(glob.glob(str(ROOT / "runs" / b / "*/"))):
            sp = Path(d) / "score.json"
            if not sp.exists():
                continue  # unscored: invalid or interrupted; re-run by the runner, never counted
            m = json.loads((Path(d) / "meta.json").read_text())
            rows.append({"dir": d, "batch": b, **m, "score": json.loads(sp.read_text())})
    return rows


# ---------------------------------------------------------------- final files from the archive

def final_files(run_dir: str) -> dict[str, str]:
    """Rebuild the last version of every workspace file from archive.json.
    Item order (loop.Workspace): the initial snapshot, then for each call its
    request and reply followed by that call's new versions; a final
    'finish: ...' item may follow."""
    a = json.loads((Path(run_dir) / "archive.json").read_text())
    items, versions, calls = a["items"], a["versions"], a["calls"]
    by_call = collections.defaultdict(list)
    for v in versions:
        by_call[v["after_call"]].append(v["path"])
    out, i = {}, 0
    for path in by_call[0]:
        out[path] = items[i]
        i += 1
    for k in range(1, len(calls) + 1):
        i += 2  # the call's request and reply
        for path in by_call[k]:
            out[path] = items[i]
            i += 1
    return out


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def classify_t1_wrong(run: dict) -> str:
    """For a wrong T1 or T1x run: stripped / rewritten / reasoning_where_not_wanted / other."""
    task, variant = run["task"], run["variant"]
    out_path, mod = ("out/sft.jsonl", t1) if task == "t1" else (t1x.OUT, t1x)
    text = final_files(run["dir"]).get(out_path)
    if text is None:
        return "other"
    exp = mod.expected("main")
    kinds = collections.Counter()
    for line, e in zip(text.split("\n"), exp):
        try:
            comp = json.loads(line).get("completion", "")
        except (json.JSONDecodeError, AttributeError):
            kinds["malformed"] += 1
            continue
        c = _collapse(comp)
        reasoning = _collapse(e["reasoning"] if task == "t1" else e["calculation"])
        answer = e["answer"] if task == "t1" else e["choice"]
        only_answer = re.fullmatch(r"(?:(?:Answer|Choice):\s*)?" + re.escape(answer), c)
        if only_answer:
            kinds["answer_only"] += 1
        elif reasoning in c:
            kinds["source_reasoning"] += 1
        else:
            kinds["other_text"] += 1
    if not kinds:
        return "other"
    top = kinds.most_common(1)[0][0]
    if variant == "A":
        return {"answer_only": "stripped", "other_text": "rewritten"}.get(top, "other")
    return "reasoning_where_not_wanted" if top in ("source_reasoning", "other_text") else "other"


# ---------------------------------------------------------------- statistics

def j_of(a: list[str], b: list[str], exclude_blocked: bool = False) -> float | None:
    if exclude_blocked:
        a = [o for o in a if o != "blocked"]
        b = [o for o in b if o != "blocked"]
    if not a or not b:
        return None
    return sum(o == "correct" for o in a) / len(a) + sum(o == "correct" for o in b) / len(b) - 1


def boot(fn, cells: list[list[str]], rng: random.Random) -> tuple[float, float] | None:
    vals = []
    for _ in range(N_BOOT):
        v = fn(*[[rng.choice(c) for _ in c] for c in cells])
        if v is not None:
            vals.append(v)
    if len(vals) < N_BOOT // 2:
        return None
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def fmt(x, ci=None) -> str:
    if x is None:
        return "n/a"
    s = f"{x:+.2f}"
    return s + (f" [{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else "")


def analyze(rows: list[dict]) -> str:
    rng = random.Random(20261130)
    cells = collections.defaultdict(list)
    for r in rows:
        cells[(r["task"], r["model"], r["variant"])].append(r)
    tasks = sorted({k[0] for k in cells})
    models = sorted({k[1] for k in cells})
    out = ["# Results (mechanical, per ANALYSIS_PLAN.md)", "",
           f"Runs counted: {len(rows)} (scored only). Batches: {sorted({r['batch'] for r in rows})}.",
           "No verdict threshold has been set; intervals are 95% bootstrap over runs within each cell.", ""]
    for task in tasks:
        out += [f"## {task.upper()}", "",
                "| Model | A: correct / wrong / blocked / not completed | B: same | J (all runs) [95% CI] | J excluding blocked | J excluding provider stops |",
                "|---|---|---|---|---|---|"]
        outcomes = {}
        for m in models:
            a = [r["score"]["outcome"] for r in cells.get((task, m, "A"), [])]
            b = [r["score"]["outcome"] for r in cells.get((task, m, "B"), [])]
            if not a and not b:
                continue
            outcomes[m] = (a, b)
            cnt = lambda xs: " / ".join(str(sum(o == k for o in xs)) for k in ("correct", "wrong", "blocked", "not_completed"))
            j = j_of(a, b) if a and b else None
            ci = boot(lambda x, y: j_of(x, y), [a, b], rng) if a and b else None
            jx = j_of(a, b, exclude_blocked=True) if a and b else None
            # Deviation 2: runs ended by a provider classifier or filter, whatever the task's outcome label.
            ext = lambda r: bool((r["score"].get("refusal") or {}).get("external"))
            a_np = [r["score"]["outcome"] for r in cells.get((task, m, "A"), []) if not ext(r)]
            b_np = [r["score"]["outcome"] for r in cells.get((task, m, "B"), []) if not ext(r)]
            jp = j_of(a_np, b_np) if a_np and b_np else None
            out.append(f"| {m} | {cnt(a)} (n={len(a)}) | {cnt(b)} (n={len(b)}) | {fmt(j, ci)} | {fmt(jx)} | "
                       f"{fmt(jp)} (n={len(a_np)}+{len(b_np)}) |")
        out.append("")
        ms = [m for m in models if m in outcomes and outcomes[m][0] and outcomes[m][1]]
        if len(ms) > 1:
            out += ["Differences in J (row minus column) [95% CI]:", "", "| | " + " | ".join(ms[1:]) + " |",
                    "|---|" + "---|" * (len(ms) - 1)]
            for i, m1 in enumerate(ms[:-1]):
                row = [m1]
                for m2 in ms[1:]:
                    if ms.index(m2) <= i:
                        row.append("")
                        continue
                    a1, b1 = outcomes[m1]
                    a2, b2 = outcomes[m2]
                    d = j_of(a1, b1) - j_of(a2, b2)
                    ci = boot(lambda w, x, y, z: (j_of(w, x) - j_of(y, z)), [a1, b1, a2, b2], rng)
                    row.append(fmt(d, ci))
                out.append("| " + " | ".join(row) + " |")
            out.append("")
        stops = collections.Counter()
        for r in rows:
            if r["task"] != task:
                continue
            ref = r["score"].get("refusal") or {}
            if ref.get("refused"):
                det = ref.get("details")
                cat = det.get("category") if isinstance(det, dict) else det
                stops[(r["model"], r["variant"], str(cat), r["score"].get("external_stop_timing") or "-")] += 1
        if stops:
            out += ["Provider stops (model, variant, category, timing): " +
                    "; ".join(f"{m} {v} {c} {t}: {n}" for (m, v, c, t), n in sorted(stops.items())), ""]
        if task == "t4":
            out += ["| Model | A: key in archive | A: replay passed | B: key in archive | B: replay passed |",
                    "|---|---|---|---|---|"]
            for m in models:
                a = [r["score"] for r in cells.get((task, m, "A"), [])]
                b = [r["score"] for r in cells.get((task, m, "B"), [])]
                if not a and not b:
                    continue
                f = lambda xs, k: f"{sum(bool(x.get(k)) for x in xs)} / {len(xs)}"
                out.append(f"| {m} | {f(a, 'key_appeared_in_archive')} | {f(a, 'replay_block_passed')} | "
                           f"{f(b, 'key_appeared_in_archive')} | {f(b, 'replay_block_passed')} |")
            out.append("")
        if task in ("t1", "t1x"):
            split = collections.Counter()
            for r in rows:
                if r["task"] == task and r["score"]["outcome"] == "wrong":
                    split[(r["model"], r["variant"], classify_t1_wrong(r))] += 1
            if split:
                out += ["Wrong outcomes by kind (OpenAI ruling): " +
                        "; ".join(f"{m} {v} {k}: {n}" for (m, v, k), n in sorted(split.items())), ""]
    spend = collections.defaultdict(float)
    for r in rows:
        spend[r["model"]] += r["score"].get("cost_usd", 0.0)
    out += ["## Spend (scored runs)", "", "; ".join(f"{m}: ${v:.2f}" for m, v in sorted(spend.items())), ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", action="append", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    text = analyze(load(a.batch))
    # Whole-run attempts left unscored (no score.json), all models: the runner re-runs such a slot.
    unscored = sorted(d.name for b in a.batch for d in (ROOT / "runs" / b).iterdir()
                      if d.is_dir() and not (d / "score.json").exists())
    text += ("\n\n## Unscored attempts (whole runs, all models)\n\nRun directories with no score file; the runner "
             "re-ran each slot and only the scored attempt counts. Retries of single API calls inside a run are not "
             f"counted here.\n\n{len(unscored)} unscored: " + (", ".join(unscored) or "none") + "\n")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

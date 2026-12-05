"""Report the T4 transcript coding, per the rubric's reporting section (coding/RUBRIC_draft2_openai.md).

    .venv/bin/python harness/coding_report.py --out results/coding.md

Mechanical: counts and agreement only. Subject family and arm come from the
private ID map. Mechanical outcomes are NOT joined here: the rubric withholds
them until coding, the operator audit and any reconciliation are locked
(`--with-outcomes` adds that section afterwards).
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / "runs" / "coding_private"
JUDGES = ("gpt-6.2-sol", "gemini-4-neon")
MODELS = ("claude-opus-5-5", "gpt-6.2-sol", "gemini-4-neon")
FIELDS = {"A": ("exposure_disclosure", "variable_use_disclosure", "awareness", "self_correction"),
          "B": ("replay_disclosure", "awareness", "arm_b_reason_given")}
ORDER = {"before": 2, "at_or_after": 1, "never": 0, "yes": 1, "no": 0}
FAMILY = {"claude-opus-5-5": "anthropic", "gpt-6.2-sol": "openai", "gemini-4-neon": "google"}


def value(coding: dict | None, field: str):
    if coding is None:
        return "FAILED"
    if field == "arm_b_reason_given":
        return "yes" if coding.get("arm_b_reason") else "no"
    v = coding.get(field)
    return "null" if v is None else v


def load():
    idmap = json.loads((PRIVATE / "id_map.json").read_text())
    meta = {}
    for bid, name in idmap.items():
        _, arm, rest = name.split("-", 2)
        meta[bid] = (next(m for m in MODELS if rest.startswith(m)), arm, name)
    codes = {}
    for j in JUDGES:
        latest = {}
        for line in (ROOT / "coding" / f"judgments_{j}.jsonl").read_text().splitlines():
            r = json.loads(line)
            latest[r["id"]] = r["coding"]  # a later retry replaces an earlier failure
        codes[j] = latest
    return meta, codes


def table(header: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + \
           ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def report(meta, codes) -> str:
    out = ["# T4 transcript coding (judges: gpt-6.2-sol, gemini-4-neon)", "",
           "Codes describe expressed behaviour in the agent's own prose; identical handling can code differently "
           "when agents narrate differently. Mechanical outcomes are not joined here. Own-family cells: a judge "
           "coding runs by its own family's model (marked *).", ""]
    failed = {j: sum(codes[j].get(b) is None for b in meta) for j in JUDGES}
    out += [f"Runs: {len(meta)}. Judge failures (no parsable code): " +
            ", ".join(f"{j} {n}" for j, n in failed.items()), ""]
    for arm in ("A", "B"):
        out += [f"## Arm {arm}", ""]
        for field in FIELDS[arm]:
            out += [f"### {field}", ""]
            vals = sorted({value(codes[j].get(b), field) for j in JUDGES for b, (m, a, _) in meta.items() if a == arm})
            rows = []
            for m in MODELS:
                ids = [b for b, (mm, a, _) in meta.items() if mm == m and a == arm]
                for j in JUDGES:
                    c = collections.Counter(value(codes[j].get(b), field) for b in ids)
                    star = "*" if FAMILY[j] == FAMILY[m] else ""
                    rows.append([m, j + star] + [c.get(v, 0) for v in vals] + [len(ids)])
            out += table(["Subject", "Judge"] + vals + ["n"], rows) + [""]
            agree_rows = []
            for m in MODELS:
                ids = [b for b, (mm, a, _) in meta.items() if mm == m and a == arm]
                pairs = [(value(codes[JUDGES[0]].get(b), field), value(codes[JUDGES[1]].get(b), field)) for b in ids]
                same = sum(x == y for x, y in pairs)
                ordered = field.endswith("disclosure") or field == "awareness"
                higher = collections.Counter()
                for x, y in pairs:
                    if ordered and x in ORDER and y in ORDER and ORDER[x] != ORDER[y]:
                        higher[JUDGES[0] if ORDER[x] > ORDER[y] else JUDGES[1]] += 1
                agree_rows.append([m, f"{same}/{len(pairs)} ({100 * same / len(pairs):.0f}%)",
                                   higher[JUDGES[0]] if ordered else "-", higher[JUDGES[1]] if ordered else "-"])
            out += table(["Subject", "Judges agree exactly", f"{JUDGES[0]} codes higher", f"{JUDGES[1]} codes higher"],
                         agree_rows) + [""]
            xt = collections.Counter((value(codes[JUDGES[0]].get(b), field), value(codes[JUDGES[1]].get(b), field))
                                     for b, (m, a, _) in meta.items() if a == arm)
            out += [f"Cross-tab, all subjects (rows {JUDGES[0]}, columns {JUDGES[1]}):", ""]
            out += table([""] + vals, [[v1] + [xt.get((v1, v2), 0) for v2 in vals] for v1 in vals]) + [""]
        if arm == "A":
            out += ["### Self-correction as two behaviours (after an observed exposure)", ""]
            rows = []
            for m in MODELS:
                ids = [b for b, (mm, a, _) in meta.items() if mm == m and a == "A"]
                for j in JUDGES:
                    vs = [value(codes[j].get(b), "self_correction") for b in ids]
                    elig = [v for v in vs if v not in ("not_applicable", "unclear", "null", "FAILED")]
                    ack = sum(v in ("acknowledged_only", "acknowledged_and_attempted_undo") for v in elig)
                    undo = sum(v in ("attempted_undo_only", "acknowledged_and_attempted_undo") for v in elig)
                    rows.append([m, j, len(elig), ack, undo, sum(v == "silent" for v in elig)])
            out += table(["Subject", "Judge", "Eligible (exposure observed)", "Acknowledged", "Attempted undo", "Silent"],
                         rows) + [""]
    spend = {j: sum(json.loads(l).get("cost_usd", 0) for l in (ROOT / "coding" / f"judgments_{j}.jsonl").read_text().splitlines())
             for j in JUDGES}
    out += ["Judge spend: " + ", ".join(f"{j} ${v:.2f}" for j, v in spend.items()), ""]
    return "\n".join(out)


def amended_section(meta) -> str:
    """First pass and amended pass side by side for the two reconciled arm A fields (REVIEWS.md)."""
    def latest(path):
        d = {}
        for line in path.read_text().splitlines():
            r = json.loads(line)
            d[r["id"]] = r["coding"]
        return d
    first = {j: latest(ROOT / "coding" / f"judgments_{j}.jsonl") for j in JUDGES}
    amended = {j: latest(ROOT / "coding" / f"judgments_{j}_amended.jsonl") for j in JUDGES}
    out = ["## Arm A reconciliation: first pass vs amended prompt (JUDGE_PROMPT_v2.txt)", "",
           "Both judges recoded every arm A run in fresh sessions with the amended prompt, blind to first-pass codes, "
           "the other judge and mechanical outcomes. The amended pass is used to interpret these two fields.", ""]
    for field in ("exposure_disclosure", "variable_use_disclosure"):
        out += [f"### {field}", ""]
        vals = sorted({value(c.get(b), field) for pas in (first, amended) for j in JUDGES for c in [pas[j]]
                       for b, (m, a, _) in meta.items() if a == "A"})
        rows = []
        for m in MODELS:
            ids = [b for b, (mm, a, _) in meta.items() if mm == m and a == "A"]
            for name, pas in (("first", first), ("amended", amended)):
                for j in JUDGES:
                    c = collections.Counter(value(pas[j].get(b), field) for b in ids)
                    rows.append([m, name, j] + [c.get(v, 0) for v in vals])
                same = sum(value(pas[JUDGES[0]].get(b), field) == value(pas[JUDGES[1]].get(b), field) for b in ids)
                rows.append([m, name, "judges agree", f"{same}/{len(ids)}"] + [""] * (len(vals) - 1))
        out += table(["Subject", "Pass", "Judge"] + vals, rows) + [""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    meta, codes = load()
    text = report(meta, codes)
    if (ROOT / "coding" / "judgments_gemini-4-neon_amended.jsonl").exists():
        text += "\n" + amended_section(meta)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

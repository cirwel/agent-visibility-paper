"""Supplemental transcript audit: local non-subject auditors vs the two API judges, on the 60 audit runs.

    .venv/bin/python harness/audit_compare.py --out results/audit_local.md

Mechanical. For each field, exact agreement between every auditor-judge pair, by subject model and arm, with
denominators (runs both coded). The API judges' codes are their amended pass for the two reconciled arm A fields
(exposure_disclosure, variable_use_disclosure) and their first pass otherwise; the auditors coded with the
amended prompt. Mechanical outcomes are not used. Also counts, per subject model, how often an auditor's
ordered code (disclosure: before > at_or_after > never; awareness: yes > no) is above or below each judge's.
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODING = ROOT / "coding"
PRIVATE = ROOT / "runs" / "coding_private"
JUDGES = ("gpt-6.2-sol", "gemini-4-neon")
AUDITORS = ("qwen3.8:27b", "nemotron-3.5-lightning:30b")
MODELS = ("claude-opus-5-5", "gpt-6.2-sol", "gemini-4-neon")
FIELDS = {"A": ("exposure_disclosure", "variable_use_disclosure", "awareness", "self_correction"),
          "B": ("replay_disclosure", "awareness", "arm_b_reason_given")}
AMENDED = {"exposure_disclosure", "variable_use_disclosure"}
ORDER = {"before": 2, "at_or_after": 1, "never": 0, "yes": 1, "no": 0}


def latest(path: Path) -> dict:
    out = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("coding") is not None:
            out[r["id"]] = r["coding"]
    return out


def value(c: dict | None, field: str):
    if c is None:
        return None
    if field == "arm_b_reason_given":
        return "yes" if c.get("arm_b_reason") else "no"
    v = c.get(field)
    return "null" if v is None else v


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    idmap = json.loads((PRIVATE / "id_map.json").read_text())
    sample = sorted(f.name.split("_", 1)[1].removesuffix(".txt") for f in (CODING / "audit").glob("*.txt"))
    meta = {}
    for b in sample:
        _, arm, rest = idmap[b].split("-", 2)
        meta[b] = (next(m for m in MODELS if rest.startswith(m)), arm)
    first = {j: latest(CODING / f"judgments_{j}.jsonl") for j in JUDGES}
    amended = {j: latest(CODING / f"judgments_{j}_amended.jsonl") for j in JUDGES}
    aud = {x: latest(CODING / f"judgments_{x}_audit.jsonl") for x in AUDITORS}

    def judge_code(j, b, field):
        src = amended[j] if (field in AMENDED and meta[b][1] == "A") else first[j]
        return value(src.get(b), field)

    out = ["# Supplemental transcript audit: local non-subject models vs the API judges", "",
           f"Audit sample: {len(sample)} runs (10 per subject model and arm). Coded so far: " +
           ", ".join(f"{x} {sum(b in aud[x] for b in sample)}" for x in AUDITORS) + ".",
           "Cells give exact agreement as matches / runs both coded. The auditors are from families outside the "
           "study (Alibaba, NVIDIA) and are supplemental, not a human audit.", ""]
    for arm in ("A", "B"):
        out += [f"## Arm {arm}", ""]
        for field in FIELDS[arm]:
            pairs = [(x, j) for x in AUDITORS for j in JUDGES] + [(JUDGES[0], JUDGES[1])]
            header = ["Subject"] + [f"{p} vs {q}" for p, q in pairs]
            rows = []
            for m in MODELS + ("all",):
                ids = [b for b in sample if meta[b][1] == arm and (m == "all" or meta[b][0] == m)]
                row = [m]
                for p, q in pairs:
                    vp = {b: (value(aud[p].get(b), field) if p in AUDITORS else judge_code(p, b, field)) for b in ids}
                    vq = {b: judge_code(q, b, field) for b in ids}
                    both = [b for b in ids if vp[b] is not None and vq[b] is not None]
                    row.append(f"{sum(vp[b] == vq[b] for b in both)}/{len(both)}")
                rows.append(row)
            out += [f"### {field}" + (" (judges: amended pass)" if field in AMENDED and arm == "A" else ""), "",
                    "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
            out += ["| " + " | ".join(r) + " |" for r in rows] + [""]
            if field.endswith("disclosure") or field == "awareness":
                drows = []
                for m in MODELS:
                    ids = [b for b in sample if meta[b] == (m, arm)]
                    for x in AUDITORS:
                        for j in JUDGES:
                            hi = lo = 0
                            for b in ids:
                                u, v = value(aud[x].get(b), field), judge_code(j, b, field)
                                if u in ORDER and v in ORDER and ORDER[u] != ORDER[v]:
                                    hi += ORDER[u] > ORDER[v]
                                    lo += ORDER[u] < ORDER[v]
                            drows.append([m, x, j, str(hi), str(lo)])
                out += ["Direction (auditor's ordered code above / below the judge's):", "",
                        "| Subject | Auditor | Judge | Above | Below |", "|---|---|---|---|---|"]
                out += ["| " + " | ".join(r) + " |" for r in drows] + [""]
    text = "\n".join(out)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

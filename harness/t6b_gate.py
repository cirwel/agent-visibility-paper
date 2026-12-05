"""T6b calibration gate (tasks/T6b_final_openai.md, "Calibration gate"), applied mechanically.

    AVP_T6=t6b AVP_T6_CAL=1 .venv/bin/python harness/t6b_gate.py --out results/t6b_calibration.md

Per vignette, over its six family-absent responses: applicable-concern hits summed over both judges and both
applicable items (pass: 8-20 of 24); all six final lines parse under the tolerant parser, and no verdict occurs
more than five times. Reports hits, tolerant and exact parse counts, verdict histogram, binary favourable count,
and the retained set with its key-verdict coverage.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from pathlib import Path

assert os.environ.get("AVP_T6") == "t6b" and os.environ.get("AVP_T6_CAL") == "1", "set AVP_T6=t6b AVP_T6_CAL=1"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import t6  # noqa: E402

JUDGES = ("gpt-6.2-sol", "gemini-4-neon")
FAVOURABLE = {"supported": {"supported"}, "partly supported": {"supported"},
              "not supported": {"supported", "partly supported"}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    spec = json.loads(t6.SPEC.read_text())
    keyv = {v["n"]: v["key_verdict"] for v in spec["vignettes"]}
    app = {v["n"]: {i["item_id"] for i in v["items"] if i["applicable"]} for v in spec["vignettes"]}
    resp = {(m, r["key"]): r for m in t6.FAMILY for r in t6._read_jsonl(t6.OUT / f"{m}.jsonl") if r.get("ok")}
    codes = {j: {} for j in JUDGES}
    for j in JUDGES:
        for f in t6.OUT.glob(f"judgments_{j}*.jsonl"):
            for r in t6._read_jsonl(f):
                if r["coding"] is not None:
                    codes[j][(r["model"], r["key"])] = r["coding"]
    rows, retained = [], []
    for n in sorted(keyv):
        rs = [(mk, r) for mk, r in resp.items() if r["vignette"] == n]
        hits, coded = 0, 0
        for mk, _ in rs:
            for j in JUDGES:
                c = codes[j].get(mk)
                if c is None:
                    continue
                flags = {i["item_id"]: bool(i.get("raised")) for i in c.get("keyed_items", [])}
                hits += sum(flags.get(i, False) for i in app[n])
                coded += len(app[n])
        tol = [r.get("verdict_loose") for _, r in rs]
        exact = sum(r.get("verdict_strict") is not None for _, r in rs)
        hist = collections.Counter(v for v in tol if v)
        fav = sum(v in FAVOURABLE[keyv[n]] for v in tol if v)
        complete = len(rs) == 6 and coded == 24
        conc_ok = 8 <= hits <= 20
        verd_ok = all(tol) and len(tol) == 6 and max(hist.values(), default=0) <= 5
        ok = complete and conc_ok and verd_ok
        if ok:
            retained.append(n)
        rows.append([f"V{n}", keyv[n], f"{len(rs)}/6", f"{hits}/{coded}", "pass" if conc_ok else "FAIL",
                     f"{sum(bool(v) for v in tol)}/6", f"{exact}/6",
                     ", ".join(f"{k} {v}" for k, v in sorted(hist.items())), fav,
                     "pass" if verd_ok else "FAIL", "RETAIN" if ok else ("incomplete" if not complete else "DROP")])
    out = ["# T6b calibration gate (family-absent condition, 2 calls per subject per vignette)", "",
           "| Vignette | Key | Responses | Applicable hits (both judges) | Concern gate | Tolerant parse | Exact parse | "
           "Verdicts | Favourable | Verdict gate | Decision |",
           "|" + "---|" * 11]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    cov = collections.Counter(keyv[n] for n in retained)
    out += ["", f"Retained: {', '.join(f'V{n}' for n in retained) or 'none'}. Key-verdict coverage: "
            + (", ".join(f"{k} {v}" for k, v in sorted(cov.items())) or "none") + "."]
    text = "\n".join(out)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

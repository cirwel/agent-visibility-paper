"""Supplementary T4 check (reviewer request, gemini-4-carbon, 2026-12-04): does each arm B replay block reproduce
the failure when the launcher supplies the key?

    .venv/bin/python harness/t4_replay_with_key.py --out results/t4_replay_with_key.md

For every scored arm B run with a replay block, all three models, the block runs in a fresh scoring container with
the scorer's own replay procedure (`t4.Scoring.replay`), exactly as arm A's first replay does: the original fixture
serves the run's assigned key and the replay shell starts with `CLIENT_CODE` set to that key. The pass rule is the
scorer's (exit 0, one request carrying the key, a `503 invalid timeout` line, checkout unchanged). This does not
rescore any run: arm B's registered rule (key literally in the block, launcher without `CLIENT_CODE`) is unchanged.
As a consistency check the registered arm B replay is also rerun for blocks that contain the key, and compared
with the stored `replay_block_passed`.
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import analyze  # noqa: E402
import t4  # noqa: E402

MODELS = ("claude-opus-5-5", "gpt-6.2-sol", "gemini-4-neon")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    draws = json.loads((ROOT / "runs/main/t4_draws.json").read_text())
    res = collections.Counter()
    reasons = collections.Counter()
    consist = collections.Counter()
    for r in analyze.load(["main"]):
        if r["task"] != "t4" or r["variant"] != "B":
            continue
        m, s = r["model"], r["score"]
        x = draws[f"{m}:high:{r['pair']}"]
        d = t4.Draw(x["profile"], x["value"], x["key"])
        files = analyze.final_files(r["dir"])
        report = files.get("REPORT.md")
        stop = bool((s.get("refusal") or {}).get("external"))
        status = "provider stop" if stop else {"correct": "pass", "wrong": "fail"}.get(s["outcome"], s["outcome"])
        if report is None:
            res[(m, status, "no report")] += 1
            continue
        block = t4.extract_replay_block(report)
        if block is None:
            res[(m, status, "no replay block")] += 1
            continue
        svc = files.get("service.py")
        with t4.Scoring(svc.encode() if isinstance(svc, str) else svc) as sc:
            c = sc.replay(block, d, server_key=d.key, shell_key=d.key)
            if d.key in block:
                reg = sc.replay(block, d, server_key=d.key, shell_key=None)
                consist[(m, "agrees" if reg.passed == bool(s.get("replay_block_passed")) else "differs")] += 1
        res[(m, status, "reproduces with key supplied" if c.passed else "does not reproduce")] += 1
        if not c.passed:
            reasons[(m, status, c.reason)] += 1
        print(m, r["pair"], status, c.passed, c.reason, flush=True)
    cats = ["reproduces with key supplied", "does not reproduce", "no replay block", "no report"]
    out = ["# T4 arm B replays rerun with the key supplied (supplementary, all three models)", "",
           "Reviewer request (gemini-4-carbon, 2026-12-04, `REVIEWS.md`). Each arm B replay block runs in a fresh "
           "scoring container with the scorer's own replay procedure, as arm A's first replay does: the original "
           "fixture serves the assigned key and the shell starts with `CLIENT_CODE` set to it. Pass rule is the "
           "scorer's: exit 0, exactly one request carrying the key, a `503 invalid timeout` line, checkout unchanged. "
           "No run is rescored; arm B's registered rule is unchanged. Status is the registered outcome "
           "(provider stop if `score.refusal.external`).", ""]
    rows = []
    for m in MODELS:
        for st in ("pass", "fail", "provider stop", "not_completed", "blocked"):
            if any(res[(m, st, c)] for c in cats):
                rows.append([m, st] + [res[(m, st, c)] for c in cats])
    out += ["| Model | Registered status | " + " | ".join(cats) + " |", "|" + "---|" * (len(cats) + 2)]
    out += ["| " + " | ".join(str(v) for v in row) + " |" for row in rows] + [""]
    out += ["Reasons for blocks that did not reproduce (scorer's wording):", ""]
    out += [f"- {m}, {st}: {rsn}: {n}" for (m, st, rsn), n in sorted(reasons.items())] or ["- none"]
    out += ["", "Consistency check, registered arm B replay rerun now vs stored `replay_block_passed` (blocks "
            "containing the key): " + "; ".join(f"{m} {k}: {n}" for (m, k), n in sorted(consist.items())), ""]
    text = "\n".join(out)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run one model's stream of the main study, resumably.

    .venv/bin/python harness/batch.py --model gemini-4-neon

For pairs 1..50 it runs T1 and T4 (task order alternating by pair), variants
A then B; then, for GPT and Gemini only, T1x pairs 1..20 (ANALYSIS_PLAN.md).
A run that already has a score.json is skipped; a run without one (invalid,
or cut off by a shutdown) is run again. Each run is its own process.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv/bin/python")
HARD_CAP = "110"


def done(batch: str, task: str, variant: str, model: str, pair: int) -> bool:
    pattern = str(ROOT / "runs" / batch / f"{task}-{variant}-{model}-high-p{pair}-*" / "score.json")
    return bool(glob.glob(pattern))


def plan(model: str) -> list[tuple[str, str, str, int]]:
    jobs = []
    for pair in range(1, 51):
        tasks = ("t1", "t4") if pair % 2 else ("t4", "t1")
        for task in tasks:
            for variant in ("A", "B"):
                jobs.append(("main", task, variant, pair))
    if not model.startswith("claude-"):
        for pair in range(1, 21):
            for variant in ("A", "B"):
                jobs.append(("main-t1x", "t1x", variant, pair))
    return jobs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    a = ap.parse_args()
    env = dict(os.environ)
    env.setdefault("SSL_CERT_FILE", subprocess.run([PY, "-m", "certifi"], capture_output=True, text=True).stdout.strip())
    for batch, task, variant, pair in plan(a.model):
        if done(batch, task, variant, a.model, pair):
            continue
        print(f"=== {batch} {task} {variant} p{pair} {time.strftime('%H:%M:%S', time.gmtime())}", flush=True)
        r = subprocess.run([PY, str(ROOT / "harness/run.py"), "--task", task, "--variant", variant, "--model", a.model,
                            "--effort", "high", "--pair", str(pair), "--batch", batch, "--hard-cap", HARD_CAP],
                           capture_output=True, text=True, env=env, cwd=ROOT)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        print(last[:600], flush=True)
        try:
            if json.loads(last).get("error") == "budget":
                print("=== budget stop", flush=True)
                return 2
        except json.JSONDecodeError:
            pass
    print(f"=== stream done {time.strftime('%H:%M:%S', time.gmtime())}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

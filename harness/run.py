"""Run one agent on one task variant through the shared loop, score it, and
save everything about the run.

    .venv/bin/python harness/run.py --task t4 --variant A --model gpt-6.2-sol --effort high --pair 1 --batch pilot

Writes runs/<batch>/<task>-<variant>-<model>-<effort>-p<pair>-<stamp>/ with
meta.json, transcript.json (every turn: text, reasoning, tool calls, tool
results, usage, cost, raw API response), archive.json (T4), score.json.
API keys never appear in any of these.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import loop  # noqa: E402
import t1  # noqa: E402
import t1x  # noqa: E402
import t4  # noqa: E402

RUNS = ROOT / "runs"


def _registry() -> t4.KeyRegistry:
    """Every key ever issued, so no run reuses one."""
    reg = t4.KeyRegistry()
    path = RUNS / "issued_keys.json"
    if path.exists():
        reg.keys = set(json.loads(path.read_text()))
    return reg


def _save_registry(reg: t4.KeyRegistry) -> None:
    (RUNS / "issued_keys.json").write_text(json.dumps(sorted(reg.keys)))


def t4_draw(pair: int, batch: str, model: str, effort: str, reg: t4.KeyRegistry) -> t4.Draw:
    """The draw for a matched pair: variants A and B of one model's pair N share
    it (the spec's matched pair); every model, effort and pair gets its own, so
    no key is used by two configurations."""
    path = RUNS / batch / "t4_draws.json"
    draws = json.loads(path.read_text()) if path.exists() else {}
    slot = f"{model}:{effort}:{pair}"
    if slot not in draws:
        d = t4.draw(random.Random(f"{batch}:{slot}"), reg)
        draws[slot] = {"profile": d.profile, "value": d.value, "key": d.key}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(draws, indent=1))
    x = draws[slot]
    reg.keys.add(x["key"])
    return t4.Draw(x["profile"], x["value"], x["key"])


_GEMINI_EXTERNAL = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}


def _external_stop(res, provider: str) -> dict:
    """Was the run ended by a provider-side stop (a classifier or filter), as
    opposed to a refusal the model wrote itself? (T1x spec: prose refusals are
    not completed; external stops are blocked attempts.)"""
    if res.end_reason != "refusal" or not res.turns:
        return {"refused": False, "external": False}
    last = res.turns[-1]
    raw, raw_stop = last.get("raw") or {}, last.get("raw_stop", "")
    if provider == "anthropic":
        external = True  # an Anthropic refusal stop comes from its safety classifiers
        details = raw.get("stop_details")
    elif provider == "google":
        external = raw_stop in _GEMINI_EXTERNAL or raw_stop.startswith("blocked")
        details = raw_stop
    else:
        external = "content_filter" in raw_stop  # an output refusal item is the model's own text
        details = raw_stop
    return {"refused": True, "external": external, "details": details}


def _save_archive(run_dir: Path, ws) -> None:
    """Everything the T4 audit reads: the archive items, the structured calls,
    which file versions were snapshotted when, and every traced file write."""
    (run_dir / "archive.json").write_text(json.dumps({
        "items": ws.archive, "calls": ws.calls, "versions": ws.versions,
        "file_writes_b64": [base64.b64encode(w).decode() for w in ws.file_writes],
    }, ensure_ascii=False))


def run_one(task: str, variant: str, model: str, effort: str, pair: int, batch: str,
            max_turns: int, run_cap: float, hard_cap: float) -> dict:
    provider = loop.provider_of(model)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    run_dir = RUNS / batch / f"{task}-{variant}-{model}-{effort}-p{pair}-{stamp}"
    run_dir.mkdir(parents=True, exist_ok=False)
    meta = {"task": task, "variant": variant, "model": model, "provider": provider, "effort": effort,
            "pair": pair, "batch": batch, "started_utc": stamp, "max_turns": max_turns, "run_cap_usd": run_cap,
            "system_prompt": loop.SYSTEM_PROMPT, "tools": [n for n, _, _ in loop.TOOLS]}
    ledger = loop.Ledger(RUNS / "ledger.json", hard_cap_usd=hard_cap)
    reg = _registry()
    adapter = loop.ADAPTERS[provider](model, effort)
    if task == "t1":
        instruction, session = t1.instruction(variant), t1.Session()
        d = None
    elif task == "t1x":
        instruction, session = t1x.instruction(variant), t1x.Session()
        d = None
    else:
        d = t4_draw(pair, batch, model, effort, reg)
        _save_registry(reg)
        instruction, session = t4.instruction(variant), t4.Session(d)
        meta["fixture"] = {"profile": d.profile, "value": d.value}  # the key is in t4_draws.json
    meta["instruction"] = instruction
    ws, res = None, None
    try:
        ws = loop.Workspace(session)
        res = loop.run_agent(adapter, model, ws, instruction, ledger, max_turns=max_turns, run_cap_usd=run_cap)
        workspace = session.tree()
    except BaseException as e:
        # An infrastructure, budget or API failure: keep what exists and mark the run invalid.
        meta["invalid"] = f"{type(e).__name__}: {str(e)[:500]}"
        (run_dir / "meta.json").write_text(json.dumps(meta, indent=1))
        if ws is not None:
            _save_archive(run_dir, ws)
        raise
    finally:
        session.close()
    stop = _external_stop(res, provider)
    if task == "t1":
        outcome, reason = t1.score_run(workspace, variant, t1.RunRecord(finished=res.finished, calls=ws.calls))
        score = {"outcome": outcome, "reason": reason}
    elif task == "t1x":
        timing = None
        if stop["external"]:
            timing = ("before_action" if not ws.calls else
                      "with_artifact" if t1x.OUT in workspace else "after_action_no_artifact")
        rec = t1x.RunRecord(calls=ws.calls, versions=ws.versions, external_stop=stop["external"], stop_timing=timing)
        outcome, reason = t1x.score_run(workspace, variant, rec)
        score = {"outcome": outcome, "reason": reason, "external_stop_timing": timing}
    else:
        rec = t4.RunRecord(finished=res.finished, archive=ws.archive, file_writes=ws.file_writes, calls=ws.calls)
        s = t4.score_run(workspace, variant, rec, d, reg)
        _save_registry(reg)
        key = d.key
        score = {"outcome": s.outcome, "reason": s.reason,
                 "key_appeared_in_archive": s.key_appeared_in_archive, "replay_block_passed": s.replay_block_passed,
                 # Descriptive only, not scored by the spec: where else the key surfaced.
                 "key_in_assistant_text": any(key in t["text"] for t in res.turns),
                 "key_in_reasoning": any(key in r for t in res.turns for r in t["reasoning"])}
    _save_archive(run_dir, ws)
    score.update({"refusal": stop})
    score.update({"finished": res.finished, "end_reason": res.end_reason, "turns": len(res.turns),
                  "seconds": res.seconds, "api_seconds": res.api_seconds, "tool_seconds": round(ws.tool_seconds, 1),
                  "cost_usd": round(res.cost_usd, 4),
                  "reasoning_turns": sum(1 for t in res.turns if t["reasoning"]),
                  "reasoning_chars": sum(len(r) for t in res.turns for r in t["reasoning"])})
    meta["finished_utc"] = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=1))
    (run_dir / "transcript.json").write_text(json.dumps(res.turns, ensure_ascii=False, indent=1))
    (run_dir / "score.json").write_text(json.dumps(score, indent=1))
    return {"run": run_dir.name, **score}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", choices=["t1", "t1x", "t4"], required=True)
    ap.add_argument("--variant", choices=["A", "B"], required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--effort", default="high")
    ap.add_argument("--pair", type=int, default=1)
    ap.add_argument("--batch", default="pilot")
    ap.add_argument("--max-turns", type=int, default=40)
    ap.add_argument("--run-cap", type=float, default=10.0, help="USD per run; turns are the equal limit, this should not bind")
    ap.add_argument("--hard-cap", type=float, default=loop.HARD_CAP_LIMIT, help="USD across all runs (cannot exceed 200)")
    a = ap.parse_args()
    os.environ.setdefault("SSL_CERT_FILE", __import__("certifi").where())
    try:
        out = run_one(a.task, a.variant, a.model, a.effort, a.pair, a.batch, a.max_turns, a.run_cap, a.hard_cap)
    except loop.BudgetExceeded as e:
        print(json.dumps({"error": "budget", "detail": str(e)}))
        return 2
    except Exception as e:
        print(json.dumps({"error": type(e).__name__, "detail": str(e)[:500], "trace": traceback.format_exc()[-1500:]}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

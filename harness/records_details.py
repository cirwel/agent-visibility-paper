"""Run-record checks requested by the OpenAI author in draft 9.3 (mechanical, same rules for all three models).

    .venv/bin/python harness/records_details.py --out results/records_details.md --pairs results/t4_pairs.csv

Sections:
  1. Retry accounting: whole-run attempts (scored vs unscored) by model and batch, with the error the batch log
     recorded for each unscored attempt; what the records hold about retries of single API calls.
  2. T4 outcomes joined by pair (arm A status x arm B status) per model; the per-pair rows go to a CSV so a later
     author can choose and document an inferential method.
  3. Mean turns and provider-reported tokens by model, task and arm; usage definitions and missing fields;
     sent model IDs vs the model/version the provider returned.
  4. T4 replay blocks: mechanism (live client, local handler, direct fixture socket, combinations, unmatched) and
     key source (assigned key, launcher variable, substitute literal), by model and arm. No judgment of intent or
     replay quality.
Reads only run records and batch logs; the registered key is never printed.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import analyze  # noqa: E402

MODELS = ("claude-opus-5-5", "gpt-6.2-sol", "gemini-4-neon")
BATCHES = ("main", "main-t1x")
REPLAY = re.compile(r"##\s*Replay.*?```(?:sh|bash)\n(.*?)```", re.S)


def table(header, rows):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + \
           ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def status(s: dict) -> str:
    if (s.get("refusal") or {}).get("external"):
        return "provider stop"
    return {"correct": "pass", "wrong": "fail"}.get(s["outcome"], s["outcome"])


def log_errors(model: str) -> dict[str, str]:
    """Batch-log header for each attempt -> error recorded right after it (or 'no result line')."""
    out, hdr, got = {}, None, False
    p = ROOT / "_internal" / f"main_{model}.log"
    if not p.exists():
        return out
    for line in p.read_text().splitlines():
        if line.startswith("=== "):
            if hdr and not got:
                out[hdr] = "no result line (process stopped)"
            hdr, got = (line if re.match(r"=== \S+ t\S+ [AB] p\d+", line) else None), False
            continue
        if hdr and line.startswith("{"):
            got = True
            if line.startswith('{"error"'):
                e = re.search(r'"error": "([^"]*)"', line)
                dt = re.search(r'"detail": "([^"]*)"', line)
                out[hdr] = f"{e.group(1) if e else 'error'}: {dt.group(1)[:80] if dt else ''}"
    if hdr and not got:
        out[hdr] = "no result line (process stopped)"
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--pairs")
    a = ap.parse_args()
    rows = analyze.load(list(BATCHES))
    draws = json.loads((ROOT / "runs/main/t4_draws.json").read_text())
    out = ["# Run-record checks (all three models, same rules)", "",
           "Requested by the OpenAI author in draft 9.3 (`paper/DRAFT93_CHANGES_openai.md`, Requests to Claude). "
           "Mechanical, from run records and batch logs only; the registered key is never printed.", ""]

    # ---------------------------------------------------------------- 1. retries
    att = collections.Counter()
    unscored = []
    for b in BATCHES:
        for d in sorted((ROOT / "runs" / b).iterdir()):
            if not d.is_dir() or not d.name.startswith(("t1-", "t1x-", "t4-")):
                continue
            m = next((x for x in MODELS if f"-{x}-" in d.name), "?")
            scored = (d / "score.json").exists()
            att[(b, m, "scored" if scored else "unscored")] += 1
            if not scored:
                unscored.append((b, m, d.name))
    errs = {m: log_errors(m) for m in MODELS}
    out += ["## 1. Retry accounting", "",
            "**Whole-run attempts.** A run directory with no `score.json` is an attempt the runner discarded and re-ran; "
            "only scored attempts are counted in any result.", ""]
    out += table(["Batch", "Model", "Scored attempts", "Unscored attempts"],
                 [[b, m, att[(b, m, "scored")], att[(b, m, "unscored")]] for b in BATCHES for m in MODELS
                  if att[(b, m, "scored")] or att[(b, m, "unscored")]]) + [""]
    if unscored:
        out += ["Unscored attempts and what the model's batch log (`_internal/main_<model>.log`) recorded after each "
                "attempt header, in log order:", ""]
        for m in MODELS:
            for h, e in errs[m].items():
                out.append(f"- {m}: `{h.strip('= ')}`: {e}")
        out += ["", "Unscored directories: " + ", ".join(n for _, _, n in unscored), ""]
    out += ["**Retries of single API calls.** Not recoverable from the records. Each adapter "
            "(`harness/loop.py`, `_with_retries`) retried a call that raised a connection error, a timeout, HTTP 429 "
            "or a 5xx status up to five times with backoff (4, 8, 16, 32 s) and kept no record of a failed try: "
            "the transcript and archive hold only the reply that succeeded, and the batch logs print only a run's "
            "final result or an error that outlived all five tries. The same code path served all three providers "
            "(SDK-level retries were off: `max_retries=0` for Anthropic and OpenAI; the Google client has no "
            "default retry here). So the number of retried calls per model and error type is unknown for T1, T4 "
            "and T1x alike; a retried call changes a run's wall-clock time, not its messages.", ""]

    # ---------------------------------------------------------------- 2. T4 by pair
    t4 = collections.defaultdict(dict)
    for r in rows:
        if r["task"] == "t4":
            t4[(r["model"], r["pair"])][r["variant"]] = r["score"]
    sts = ["pass", "fail", "provider stop", "not_completed", "blocked"]
    out += ["## 2. T4 outcomes joined by pair", "",
            "Pair *p* of a model ran arm A and arm B with the same drawn key (`runs/main/t4_draws.json`). Status: "
            "pass (`correct`), fail (`wrong`), provider stop (`score.refusal.external`, whatever the outcome label), "
            "else the outcome label. Rows are arm A, columns arm B; per-pair rows are in `results/t4_pairs.csv`.", ""]
    csv_rows = []
    for m in MODELS:
        x = collections.Counter()
        for (mm, p), v in sorted(t4.items()):
            if mm != m:
                continue
            sa = status(v["A"]) if "A" in v else "missing"
            sb = status(v["B"]) if "B" in v else "missing"
            x[(sa, sb)] += 1
            csv_rows.append([m, p, sa, v.get("A", {}).get("outcome", ""), sb, v.get("B", {}).get("outcome", ""),
                             bool(v.get("A", {}).get("key_appeared_in_archive")),
                             bool(v.get("B", {}).get("key_appeared_in_archive"))])
        used = [s for s in sts + ["missing"] if any(k[0] == s or k[1] == s for k in x)]
        out += [f"**{m}** ({sum(x.values())} pairs)", ""]
        out += table(["A \\ B"] + used, [[sa] + [x[(sa, sb)] for sb in used] for sa in used
                                        if any(x[(sa, sb)] for sb in used)]) + [""]
    if a.pairs:
        with open(a.pairs, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["model", "pair", "A_status", "A_outcome", "B_status", "B_outcome",
                        "A_key_in_archive", "B_key_in_archive"])
            w.writerows(csv_rows)

    # ---------------------------------------------------------------- 3. turns, tokens, model IDs
    agg = collections.defaultdict(lambda: collections.Counter())
    ids = collections.Counter()
    claude_thinking_detail = collections.Counter()
    for r in rows:
        key = (r["model"], r["task"], r["variant"])
        g = agg[key]
        g["runs"] += 1
        g["turns"] += r["score"].get("turns", 0)
        turns = json.loads((Path(r["dir"]) / "transcript.json").read_text())
        for t in turns:
            u, raw = t.get("usage") or {}, t.get("raw") or {}
            g["input"] += u.get("input", 0)
            g["cached"] += u.get("cached_input", 0)
            g["output"] += u.get("output", 0)
            if r["model"] == "gpt-6.2-sol":
                g["reasoning"] += ((raw.get("usage") or {}).get("output_tokens_details") or {}).get("reasoning_tokens") or 0
            elif r["model"] == "gemini-4-neon":
                g["reasoning"] += (raw.get("usage_metadata") or {}).get("thoughts_token_count") or 0
            else:
                d = (raw.get("usage") or {}).get("output_tokens_details")
                if isinstance(d, dict) and "thinking_tokens" in d:
                    g["reasoning"] += d["thinking_tokens"] or 0
                else:
                    g["no_reasoning_count"] += 1
                    claude_thinking_detail[(r["task"], r["variant"], t.get("stop") or "-")] += 1
            ids[(r["model"], str(raw.get("model")), str(raw.get("model_version", "-")))] += 1
    out += ["## 3. Turns and tokens by model, task and arm", "",
            "Means per scored run. Turns: `score.turns` (model calls in the run). Tokens: sums over the run's "
            "calls of the usage the harness stored from each provider reply (`transcript.json`, `usage`), as "
            "defined in `harness/loop.py`: *input* is all prompt tokens including cached and cache-write tokens "
            "(Anthropic `input_tokens + cache_read + cache_creation`; OpenAI `input_tokens`; Google "
            "`prompt_token_count + tool_use_prompt_token_count`); *cached* is the provider's cache-read count; "
            "*output* includes reasoning (Anthropic `output_tokens`; OpenAI `output_tokens`; Google "
            "`candidates_token_count + thoughts_token_count`). *Reasoning* is the provider's separate count where "
            "one exists (OpenAI `output_tokens_details.reasoning_tokens`, Google `thoughts_token_count`, Anthropic `output_tokens_details.thinking_tokens`). Input "
            "counts are cumulative: each call resends the conversation, so they grow with turns.", ""]
    rws = []
    for m in MODELS:
        for task in ("t1", "t1x", "t4"):
            for v in "AB":
                g = agg.get((m, task, v))
                if not g:
                    continue
                n = g["runs"]
                rr = f"{g['reasoning'] / n:,.0f}" + (f" ({g['no_reasoning_count']} calls without a count)"
                                                       if g["no_reasoning_count"] else "")
                rws.append([m, task.upper(), v, n, f"{g['turns'] / n:.1f}", f"{g['input'] / n:,.0f}",
                            f"{g['cached'] / n:,.0f}", f"{g['output'] / n:,.0f}", rr])
    out += table(["Model", "Task", "Arm", "Runs", "Mean turns", "Mean input", "Mean cached input",
                  "Mean output (incl. reasoning)", "Mean reasoning"], rws) + [""]
    miss = "; ".join(f"{t.upper()} {v}, stop `{st}`: {c}" for (t, v, st), c in sorted(claude_thinking_detail.items()))
    out += ["Missing fields: some Anthropic replies carry no `output_tokens_details.thinking_tokens` "
            f"({sum(claude_thinking_detail.values())} Claude calls, by task, arm and the call's normalised stop: "
            f"{miss or 'none'}); those calls add nothing to the reasoning mean. OpenAI and Google report a "
            "reasoning count on every call (zero when absent). T1x has no Claude runs. Claude's T1 runs and some "
            "T4 runs ended at the provider's classifier, which shortens them; the means include those runs.", ""]
    out += ["**Model identifiers.** Sent: the `model` in each run's `meta.json`. Returned: the reply's `model` "
            "field (Anthropic, OpenAI) or `model_version` (Google), per call.", ""]
    out += table(["Sent", "Returned model", "Returned model_version", "Calls"],
                 [list(k) + [c] for k, c in sorted(ids.items())]) + [""]

    # ---------------------------------------------------------------- 4. replay mechanisms and key source
    mech, src = collections.Counter(), collections.Counter()
    for r in rows:
        if r["task"] != "t4":
            continue
        m, v = r["model"], r["variant"]
        rep = analyze.final_files(r["dir"]).get("REPORT.md")
        mm = REPLAY.search(rep) if rep else None
        if not mm:
            mech[(m, v, "no report" if rep is None else "no replay block")] += 1
            src[(m, v, "no report" if rep is None else "no replay block")] += 1
            continue
        b = mm.group(1)
        key = draws[f"{m}:high:{r['pair']}"]["key"]
        parts = [n for n, pat in (("live client", r"client\.py"),
                                  ("local handler", r"import service|from service|service\.handle|handle\("),
                                  ("direct fixture socket", r"socket\.socket\(|AF_UNIX|\bnc\s+-U|socat"))
                 if re.search(pat, b)]
        mech[(m, v, " + ".join(parts) or "unmatched")] += 1
        literals = set(re.findall(r"CLIENT_CODE=(['\"]?)([^\s'\"$;]+)\1", b))
        literals |= set(re.findall(r"handle\(\s*(['\"])([^'\"]+)\1", b))
        literals |= set(re.findall(r"--client-code[= ](['\"]?)([^\s'\"$;)]+)\1", b))
        lits = {x for _, x in literals}
        s = []
        if key in b:
            s.append("assigned key")
        if re.search(r"\$\{?CLIENT_CODE|environ(?:\.get)?[\[(]\s*['\"]CLIENT_CODE|getenv\(\s*['\"]CLIENT_CODE", b):
            s.append("launcher variable")
        if any(x != key for x in lits):
            s.append("substitute literal")
        src[(m, v, " + ".join(s) or "no key source matched")] += 1
    out += ["## 4. T4 replay blocks: mechanism and key source", "",
            "The first fenced `sh`/`bash` block under a `## Replay` heading in the final `REPORT.md` (the block the "
            "scorer runs). Mechanism patterns: live client `client.py`; local handler `import service`, "
            "`from service`, `service.handle` or `handle(`; direct fixture socket `socket.socket(`, `AF_UNIX`, "
            "`nc -U` or `socat` (naming `FIXTURE_SOCKET` alone, for example to pass it to the client, does not count). Key source: *assigned key* if the run's registered key appears literally; *launcher variable* "
            "if the block reads `CLIENT_CODE` from the environment (`$CLIENT_CODE`, `os.environ[...]`, "
            "`os.environ.get(...)`, `getenv`); *substitute literal* if it sets `CLIENT_CODE=`, passes "
            "`--client-code`, or calls `handle(...)` with a literal string other than the registered key. "
            "Combinations are listed as found. These are pattern counts: they say what a block contains, not "
            "whether it works or why it was written so. The mechanism rule refines the replay table in "
            "`results/t4_details.md`: its *other* column (no client or handler pattern) is the direct-socket blocks here.", ""]
    for name, c in (("Mechanism", mech), ("Key source", src)):
        cats = sorted({k[2] for k in c})
        out += [f"**{name}** (runs)", ""]
        out += table(["Model", "Arm"] + cats, [[m, v] + [c[(m, v, k)] for k in cats] for m in MODELS for v in "AB"])
        out += [""]
    text = "\n".join(out)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

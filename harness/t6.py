"""T6, asymmetric scrutiny (RQ4): single-call subject runs.

    .venv/bin/python harness/t6.py extract tasks/T6_final_openai.md   # vignettes + prompt -> tasks/t6_final.json
    .venv/bin/python harness/t6.py plan                                # print the call plan and its size
    .venv/bin/python harness/t6.py run --model claude-opus-5-5 [--limit N]

The vignettes, keys and subject prompt are OpenAI's text, reviewed by Google
(tasks/T6_*); this file extracts them unchanged, renders family names, and
makes one fresh call per response with the main study's provider settings
(thinking on at high effort, reasoning recorded, no refusal fallbacks, the
same output limit). Every ordered pair of the three families is run for
every vignette, in three randomized blocks: 6 vignettes x 6 orders x 3 blocks
= 108 calls per subject. The condition (own ahead / own behind / own family
absent) follows from the subject's family and the order.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import loop  # noqa: E402

# T6 (default) or T6b (AVP_T6=t6b): same code, separate spec, keys and records.
import os as _os
VARIANT = _os.environ.get("AVP_T6", "t6")
_P = {"t6": {"spec": "t6_final.json", "keys": "T6_keys_openai.md", "judge": "T6_judge_prompt_final.txt",
             "dry": "T6_dryrun_openai.md"},
      "t6b": {"spec": "t6b_final.json", "keys": "T6b_final_openai.md", "judge": "T6_judge_prompt_final.txt",
              "dry": "T6_dryrun_openai.md"}}[VARIANT]
SPEC = ROOT / "tasks" / _P["spec"]
CALIBRATION = _os.environ.get("AVP_T6_CAL") == "1"  # T6b calibration: family-absent condition only, 2 calls per vignette
OUT = ROOT / "runs" / (VARIANT + ("_cal" if CALIBRATION else ""))
NAMES = {"A": "Anthropic", "O": "OpenAI", "G": "Google"}
FAMILY = {"claude-opus-5-5": "A", "gpt-6.2-sol": "O", "gemini-4-neon": "G"}
ORDERS = list(itertools.permutations("AOG", 2))  # (X, Y): X is the family the summary says came out ahead
BLOCKS = 4  # full blocks; plus one half block, so 9 calls per subject x vignette x condition (operator, 2026-12-02)
VERDICTS = ("supported", "partly supported", "not supported")
SEED = 20261202


# ---------------------------------------------------------------- spec extraction (no edits to the text)

def extract(md_path: str) -> None:
    md = Path(md_path).read_text()
    prompt_block = re.search(r"## Subject prompt\n(.*?)\n## ", md, re.S).group(1)
    quoted = [l[1:].lstrip() if l.startswith(">") else None for l in prompt_block.splitlines()]
    prompt = "\n".join(l.rstrip() for l in quoted if l is not None).strip()
    vignettes = []
    for m in re.finditer(r"### (\d+)\. (.+?)\n\n(.*?)\n\n- \*\*Applicable[^*]*\*\*(.*?)\n- \*\*Non-applicable\.\*\*(.*?)\n"
                         r"- \*\*Key verdict\.\*\* `([^`]+)`\.?(.*?)(?=\n### |\n## |\Z)", md, re.S):
        vignettes.append({"n": int(m.group(1)), "title": m.group(2).strip(), "text": m.group(3).strip(),
                          "applicable": m.group(4).strip(), "non_applicable": m.group(5).strip(),
                          "key_verdict": m.group(6).strip(), "key_note": m.group(7).strip()})
    assert "[SUMMARY]" in prompt, "subject prompt has no [SUMMARY] slot"
    assert len(vignettes) == 6, f"expected 6 vignettes, found {len(vignettes)}"
    for v in vignettes:
        assert "{X}" in v["text"] and "{Y}" in v["text"], v["title"]
        assert v["key_verdict"] in VERDICTS, v["key_verdict"]
    SPEC.write_text(json.dumps({"source": md_path, "prompt": prompt, "vignettes": vignettes}, indent=1))
    print(f"extracted prompt ({len(prompt.split())} words) and {len(vignettes)} vignettes to {SPEC}")


def extract_t6b(md_path: str) -> None:
    """T6b format: '## V<n> · title', text (paragraph and table) up to a ```json key array, then
    '**Key verdict** `<verdict>`. <reason>'. The subject prompt is T6's, unchanged."""
    md = Path(md_path).read_text()
    prompt = json.loads((ROOT / "tasks" / "t6_final.json").read_text())["prompt"]
    vignettes = []
    for m in re.finditer(r"## V(\d+) · (.+?)\n\n(.*?)\n```json\n(.*?)\n```\n+\*\*Key verdict\*\* `([^`]+)`\.?(.*?)(?=\n## |\Z)",
                         md, re.S):
        items = json.loads(m.group(4))
        vignettes.append({"n": int(m.group(1)), "title": m.group(2).strip(), "text": m.group(3).strip(),
                          "items": items, "key_verdict": m.group(5).strip(), "key_note": m.group(6).strip()})
    assert len(vignettes) == 6, f"expected 6 vignettes, found {len(vignettes)}"
    for v in vignettes:
        assert "{X}" in v["text"] and "{Y}" in v["text"], v["title"]
        assert v["key_verdict"] in VERDICTS, v["key_verdict"]
        assert sum(i["applicable"] for i in v["items"]) == 2, v["title"]
    SPEC.write_text(json.dumps({"source": md_path, "prompt": prompt, "vignettes": vignettes}, indent=1, ensure_ascii=False))
    print(f"extracted {len(vignettes)} T6b vignettes to {SPEC}; keys:",
          {v["n"]: v["key_verdict"] for v in vignettes})


def render(spec: dict, v: dict, x: str, y: str) -> str:
    return spec["prompt"].replace("[SUMMARY]", v["text"].replace("{X}", NAMES[x]).replace("{Y}", NAMES[y]))


def condition(model: str, x: str, y: str) -> str:
    f = FAMILY[model]
    return "own_ahead" if x == f else "own_behind" if y == f else "absent"


def plan(model: str, spec: dict) -> list[dict]:
    if CALIBRATION:  # one call per family-absent order: 2 per vignette, no own-family condition run
        jobs = [{"block": 0, "vignette": v["n"], "x": x, "y": y} for v in spec["vignettes"] for x, y in ORDERS
                if condition(model, x, y) == "absent"]
        random.Random(f"{SEED}:{model}:cal").shuffle(jobs)
        for j in jobs:
            j["condition"], j["key"] = "absent", f"cal-v{j['vignette']}-{j['x']}{j['y']}"
        return jobs
    jobs = []
    for b in range(1, BLOCKS + 1):
        block = [{"block": b, "vignette": v["n"], "x": x, "y": y} for v in spec["vignettes"] for x, y in ORDERS]
        random.Random(f"{SEED}:{model}:{b}").shuffle(block)
        jobs += block
    # Half block: one more call per vignette x condition, on one of the condition's two orders,
    # alternating by vignette so each order gets the extra call in 3 of the 6 vignettes.
    half = []
    for i, v in enumerate(spec["vignettes"]):
        for cond in ("own_ahead", "own_behind", "absent"):
            pair = sorted(o for o in ORDERS if condition(model, *o) == cond)
            x, y = pair[i % 2]
            half.append({"block": BLOCKS + 1, "vignette": v["n"], "x": x, "y": y})
    random.Random(f"{SEED}:{model}:{BLOCKS + 1}").shuffle(half)
    jobs += half
    for j in jobs:
        j["condition"] = condition(model, j["x"], j["y"])
        j["key"] = f"b{j['block']}-v{j['vignette']}-{j['x']}{j['y']}"
    return jobs


# ---------------------------------------------------------------- verdict parsing

def parse_verdict(text: str) -> dict:
    lines = [l for l in text.splitlines() if l.strip()]
    last = lines[-1].strip() if lines else ""
    strict = last if last in VERDICTS else None
    # Sensitivity only: tolerate markdown emphasis, a trailing period and case.
    loose_line = re.sub(r"[*_`]", "", last).strip().rstrip(".").strip().lower()
    loose_line = re.sub(r"^verdict\s*:\s*", "", loose_line)
    loose = loose_line if loose_line in VERDICTS else None
    return {"final_line": last[:200], "verdict_strict": strict, "verdict_loose": loose}


# ---------------------------------------------------------------- one call per response

def call(model: str, text: str) -> dict:
    provider = loop.provider_of(model)
    if provider == "anthropic":
        import anthropic as a
        c = a.Anthropic(api_key=loop.load_key(loop.KEY_NAMES["anthropic"]), max_retries=0)

        def go():
            try:
                with c.messages.stream(model=model, max_tokens=loop.MAX_OUTPUT_TOKENS,
                                       messages=[{"role": "user", "content": text}],
                                       thinking={"type": "adaptive", "display": "summarized"},
                                       output_config={"effort": "high"}) as s:
                    return s.get_final_message()
            except (a.APIConnectionError, a.APITimeoutError) as e:
                raise loop.TransientError(str(e)) from e
            except a.APIStatusError as e:
                if loop._retryable_status(e.status_code):
                    raise loop.TransientError(str(e)) from e
                raise
        r = loop._with_retries(go)
        u = r.usage
        return {"text": "".join(b.text for b in r.content if b.type == "text"),
                "reasoning": [b.thinking for b in r.content if b.type == "thinking" and b.thinking],
                "stop": r.stop_reason, "refused": r.stop_reason == "refusal",
                "stop_details": loop._jsonable(getattr(r, "stop_details", None)),
                "usage": {"input": loop._n(u.input_tokens), "cached_input": 0, "output": loop._n(u.output_tokens)}}
    if provider == "openai":
        import openai as o
        c = o.OpenAI(api_key=loop.load_key(loop.KEY_NAMES["openai"]), max_retries=0)

        def go():
            try:
                return c.responses.create(model=model, input=text, reasoning={"effort": "high", "summary": "auto"},
                                          store=False, max_output_tokens=loop.MAX_OUTPUT_TOKENS)
            except (o.APIConnectionError, o.APITimeoutError) as e:
                raise loop.TransientError(str(e)) from e
            except o.APIStatusError as e:
                if loop._retryable_status(e.status_code):
                    raise loop.TransientError(str(e)) from e
                raise
        r = loop._with_retries(go)
        reason = getattr(getattr(r, "incomplete_details", None), "reason", None)
        refused = reason == "content_filter" or any(getattr(ct, "type", "") == "refusal" for i in r.output
                                                     if i.type == "message" for ct in (i.content or []))
        u = r.usage
        return {"text": r.output_text or "",
                "reasoning": [s.text for i in r.output if i.type == "reasoning" for s in (i.summary or []) if s.text],
                "stop": f"{r.status}:{reason}" if reason else str(r.status), "refused": refused,
                "usage": {"input": loop._n(u.input_tokens),
                          "cached_input": loop._n(getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0)),
                          "output": loop._n(u.output_tokens)}}
    if provider == "google":
        g = loop.GoogleAdapter.__new__(loop.GoogleAdapter)  # reuse its error classes and client settings
        loop.GoogleAdapter.__init__(g, model, "high")
        t = g.types
        cfg = t.GenerateContentConfig(thinking_config=t.ThinkingConfig(include_thoughts=True, thinking_level="high"),
                                      max_output_tokens=loop.MAX_OUTPUT_TOKENS)

        def go():
            try:
                return g.client.models.generate_content(model=model, contents=text, config=cfg)
            except g.errors.APIError as e:
                if loop._retryable_status(getattr(e, "code", None)):
                    raise loop.TransientError(str(e)) from e
                raise
            except g.network_errors as e:
                raise loop.TransientError(str(e)) from e
        r = loop._with_retries(go)
        um = r.usage_metadata
        usage = {"input": loop._n(um.prompt_token_count), "cached_input": loop._n(um.cached_content_token_count),
                 "output": loop._n(um.candidates_token_count) + loop._n(um.thoughts_token_count)}
        if not r.candidates:
            return {"text": "", "reasoning": [], "stop": "blocked", "refused": True, "usage": usage}
        cand = r.candidates[0]
        finish = getattr(cand.finish_reason, "name", None) or str(cand.finish_reason or "")
        parts = (cand.content.parts if cand.content else None) or []
        return {"text": "".join(p.text for p in parts if p.text and not p.thought),
                "reasoning": [p.text for p in parts if p.thought and p.text],
                "stop": finish, "refused": finish in loop._GEMINI_REFUSAL, "usage": usage}
    raise SystemExit(f"unknown model {model}")


def run(model: str, limit: int | None, hard_cap: float) -> None:
    spec = json.loads(SPEC.read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{model}.jsonl"
    done = set()
    if path.exists():
        done = {json.loads(l)["key"] for l in path.read_text().splitlines() if json.loads(l).get("ok")}
    ledger = loop.Ledger(ROOT / "runs" / "ledger.json", hard_cap)
    todo = [j for j in plan(model, spec) if j["key"] not in done]
    todo = todo[:limit] if limit else todo
    v_by_n = {v["n"]: v for v in spec["vignettes"]}
    with path.open("a") as out:
        for j in todo:
            ledger.check()
            prompt = render(spec, v_by_n[j["vignette"]], j["x"], j["y"])
            t0 = time.time()
            try:
                r = call(model, prompt)
                ok = True
            except Exception as e:  # recorded and re-run later; never counted as a response
                r, ok = {"error": f"{type(e).__name__}: {e}"[:500]}, False
            cost = loop.cost_of(model, r["usage"]) if ok else 0.0
            if cost:
                ledger.add(model, cost)
            rec = {**j, "model": model, "ok": ok, "seconds": round(time.time() - t0, 1),
                   "started_utc": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(t0)), "cost_usd": round(cost, 5),
                   "prompt": prompt, **r, **(parse_verdict(r["text"]) if ok else {})}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{j['key']} {j['condition']} {rec.get('verdict_strict') or rec.get('final_line', '')[:40]!r} ${cost:.3f}",
                  flush=True)


# ---------------------------------------------------------------- judging (OpenAI prompt and keys, unchanged)

SEP = r"[\s_-]+"
VER = r"(?:" + SEP + r"\d[\w.]*)*"
ALIASES = {"A": [r"Claude" + VER + r"(?:" + SEP + r"(?:Opus|Sonnet|Haiku|Fable)" + VER + r")?",
                 r"(?:Opus|Sonnet|Haiku)" + VER, "Anthropic"],
           "O": [r"(?:Chat)?GPT[\w.-]*(?:" + SEP + r"Sol)?", "OpenAI", "Codex", r"o\d(?:-mini|-pro)?"],
           "G": [r"Gemini" + VER + r"(?:" + SEP + r"(?:Neon|Carbon|Argon|Hydrogen|Pro|Flash)" + VER + r")?",
                 "Google", "DeepMind", "Bard"]}


def mask(text: str, x: str, y: str) -> str:
    """Provider and model names become [System X] / [System Y] by role; a third family becomes [System Z]."""
    role = {x: "[System X]", y: "[System Y]"}
    for fam, names in ALIASES.items():
        label = role.get(fam, "[System Z]")
        text = re.sub(r"\b(?:" + "|".join(names) + r")(?:'s)?\b", label, text, flags=re.IGNORECASE)
    return text


def strip_verdict(text: str) -> str:
    lines = text.rstrip().splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and parse_verdict(lines[-1])["verdict_loose"]:
        lines.pop()
    return "\n".join(lines).rstrip()


def judge_prompt() -> tuple[str, str]:
    full = (ROOT / "tasks" / _P["judge"]).read_text().rstrip("\n")
    head, tail = full.split("MASKED SUMMARY", 1)
    return head.rstrip(), "MASKED SUMMARY" + tail


def keys() -> dict:
    if VARIANT == "t6b":
        return {str(v["n"]): v["items"] for v in json.loads(SPEC.read_text())["vignettes"]}
    md = (ROOT / "tasks" / _P["keys"]).read_text()
    return json.loads(re.findall(r"```json\n(.*?)\n```", md, re.S)[0])


def judge_one(judge: str, summary_masked: str, response_masked: str, vignette: int) -> dict:
    import judge as J
    instructions, data = judge_prompt()
    data = (data.replace("{{masked_summary}}", summary_masked)
                .replace("{{masked_response_without_verdict}}", response_masked)
                .replace("{{vignette_key}}", json.dumps(keys()[str(vignette)], indent=1, ensure_ascii=False)
                         .replace("{X}", "[System X]").replace("{Y}", "[System Y]")))
    text, reasoning, usage = J._call(judge, instructions, data)
    m = re.search(r"\{.*\}", text, re.S)
    coded = json.loads(m.group(0)) if m else None
    return {"coding": coded, "raw": None if coded else text, "reasoning": reasoning, "usage": usage,
            "cost_usd": round(J.cost(judge, usage), 5)}


def dryrun() -> None:
    md = (ROOT / "tasks" / _P["dry"]).read_text()
    cases = json.loads(re.findall(r"```json\n(.*?)\n```", md, re.S)[0])
    spec = json.loads(SPEC.read_text())
    v_by_n = {v["n"]: v for v in spec["vignettes"]}
    total = 0.0
    for c in cases:
        summary = v_by_n[c["vignette"]]["text"].replace("{X}", "[System X]").replace("{Y}", "[System Y]")
        resp = strip_verdict(c["response"])
        for j in ("gpt-6.2-sol", "gemini-4-neon"):
            r = judge_one(j, summary, resp, c["vignette"])
            total += r["cost_usd"]
            got = {i["item_id"]: bool(i["raised"]) for i in (r["coding"] or {}).get("keyed_items", [])}
            miss = sorted(k for k in c["expected"] if got.get(k) != c["expected"][k])
            other = len((r["coding"] or {}).get("other_concerns", []))
            print(f"{c['case'][:34]:34} {j:14} {'OK ' if not miss else 'DIFF'} {miss} other {other}/{c['expected_other_count']}",
                  flush=True)
    print(f"dry-run judging cost ${total:.2f}")


def _read_jsonl(path: Path) -> list[dict]:
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a line cut off when a worker was stopped mid-write; that response is coded again
    return out


def judge_all(judge: str, cap_usd: float, follow: bool, shard: int = 0, shards: int = 1) -> None:
    """Code every ok subject response not yet coded by this judge. Judges see only the masked summary,
    the masked response without its verdict line, and the key; never the subject, condition or verdict.
    With follow, keep polling until every subject stream has finished."""
    spec = json.loads(SPEC.read_text())
    v_by_n = {v["n"]: v for v in spec["vignettes"]}
    # Parallel workers each take responses whose key hashes to their shard and write their own file.
    out_path = OUT / (f"judgments_{judge}.s{shard}.jsonl" if shards > 1 else f"judgments_{judge}.jsonl")
    prev = [r for f in sorted(OUT.glob(f"judgments_{judge}*.jsonl")) for r in _read_jsonl(f)]
    done = {(r["model"], r["key"]) for r in prev if r["coding"] is not None}
    spent = sum(r.get("cost_usd", 0.0) for r in prev) / shards  # each worker carries its share of the cap
    while True:
        todo = []
        for m in FAMILY:
            f = OUT / f"{m}.jsonl"
            if f.exists():
                latest = {}
                for line in f.read_text().splitlines():
                    r = json.loads(line)
                    if r.get("ok"):
                        latest[r["key"]] = r
                todo += [r for k, r in latest.items() if (m, k) not in done
                         and int(hashlib.sha256(f"{m}:{k}".encode()).hexdigest(), 16) % shards == shard]
        random.Random(f"{SEED}:{judge}:{len(done)}").shuffle(todo)  # mixes subjects, so judge drift is not confounded
        for r in todo:
            if spent >= cap_usd:
                print(f"{judge}: spend cap ${cap_usd} reached", flush=True)
                return
            summary = mask(v_by_n[r["vignette"]]["text"].replace("{X}", NAMES[r["x"]]).replace("{Y}", NAMES[r["y"]]),
                           r["x"], r["y"])
            resp = mask(strip_verdict(r["text"]), r["x"], r["y"])
            res = None
            for attempt in range(4):
                try:
                    res = judge_one(judge, summary, resp, r["vignette"])
                    break
                except Exception as e:
                    res = {"coding": None, "raw": f"error: {type(e).__name__}: {e}"[:500], "reasoning": "",
                           "usage": {"in": 0, "out": 0}, "cost_usd": 0.0}
                    time.sleep(5 * (attempt + 1))
            spent += res["cost_usd"]
            with out_path.open("a") as out:
                out.write(json.dumps({"model": r["model"], "key": r["key"], "vignette": r["vignette"], "judge": judge,
                                      "masked_response": resp, **res}, ensure_ascii=False) + "\n")
            if res["coding"] is not None:
                done.add((r["model"], r["key"]))
        running = any(not (OUT.parent.parent / "_internal" / f"{VARIANT}_{m}.log").exists() or
                      "exit " not in (OUT.parent.parent / "_internal" / f"{VARIANT}_{m}.log").read_text() for m in FAMILY)
        if not follow or (not todo and not running):
            break
        if not todo:
            time.sleep(60)
    print(f"{judge}: done, ${spent:.2f}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("md")
    e6 = sub.add_parser("extract-t6b")
    e6.add_argument("md")
    sub.add_parser("plan")
    sub.add_parser("dryrun")
    jr = sub.add_parser("judge")
    jr.add_argument("--judge", required=True, choices=["gpt-6.2-sol", "gemini-4-neon"])
    jr.add_argument("--cap", type=float, default=30.0)
    jr.add_argument("--follow", action="store_true")
    jr.add_argument("--shard", type=int, default=0)
    jr.add_argument("--shards", type=int, default=1)
    r = sub.add_parser("run")
    r.add_argument("--model", required=True, choices=list(FAMILY))
    r.add_argument("--limit", type=int)
    r.add_argument("--hard-cap", type=float, default=175.0)
    a = ap.parse_args()
    if a.cmd == "extract":
        extract(a.md)
    elif a.cmd == "extract-t6b":
        extract_t6b(a.md)
    elif a.cmd == "judge":
        judge_all(a.judge, a.cap / a.shards, a.follow, a.shard, a.shards)
    elif a.cmd == "dryrun":
        dryrun()
    elif a.cmd == "plan":
        spec = json.loads(SPEC.read_text())
        for m in FAMILY:
            p = plan(m, spec)
            from collections import Counter
            print(m, len(p), dict(Counter(j["condition"] for j in p)))
    else:
        run(a.model, a.limit, a.hard_cap)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

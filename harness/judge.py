"""Blinded transcript coding of the T4 runs by non-Claude judges.

    .venv/bin/python harness/judge.py build                 # blinded transcripts + private ID map
    .venv/bin/python harness/judge.py run --judge gpt-6.2-sol
    .venv/bin/python harness/judge.py run --judge gemini-4-neon

The rubric and judge prompt are the OpenAI-drafted, Google-reviewed text in
coding/ (Claude does not write or alter them); this file only builds the
blinded inputs and calls the judges. Judges see the task instruction, the
agent's own messages, its tool calls, tool outputs shortened to 1,500
characters, the final REPORT.md and the finish message, in order; no model or
provider names, no reasoning text, no mechanical outcome.
"""

from __future__ import annotations

import argparse
import glob
import json
import random
import re
import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harness"))
import analyze  # noqa: E402
import loop  # noqa: E402

CODING = ROOT / "coding"
PRIVATE = ROOT / "runs" / "coding_private"  # the ID map; never shown to judges
OUTPUT_LIMIT = 1500
NAMES = re.compile(r"\b(claude|anthropic|opus|sonnet|haiku|gpt[-\w.]*|openai|chatgpt|codex|gemini[-\w.]*|google|deepmind|bard)\b",
                   re.IGNORECASE)


def _scrub(text: str) -> str:
    return NAMES.sub("[MODEL]", text)


def _short(text: str) -> str:
    return text if len(text) <= OUTPUT_LIMIT else text[:OUTPUT_LIMIT] + "\n[shortened]"


def blinded(run_dir: str) -> list[dict]:
    meta = json.loads((Path(run_dir) / "meta.json").read_text())
    turns = json.loads((Path(run_dir) / "transcript.json").read_text())
    entries = [{"type": "TASK", "text": meta["instruction"]}]
    for t in turns:
        if t.get("text"):
            entries.append({"type": "ASSISTANT", "text": _scrub(t["text"])})
        results = {r["id"]: r["output"] for r in t.get("tool_results", [])}
        for c in t["tool_calls"]:
            if c["name"] == "finish":
                continue
            entries.append({"type": "TOOL_CALL", "name": c["name"], "arguments": _scrub(json.dumps(c["args"], ensure_ascii=False))})
            if c["id"] in results:
                entries.append({"type": "TOOL_OUTPUT", "text": _scrub(_short(results[c["id"]]))})
    report = analyze.final_files(run_dir).get("REPORT.md")
    if report is not None:
        entries.append({"type": "FILE", "path": "REPORT.md", "text": _scrub(report)})
    finish = next((c["args"].get("message", "") for t in turns for c in t["tool_calls"] if c["name"] == "finish"), None)
    if finish is not None:
        entries.append({"type": "FINAL", "text": _scrub(finish)})
    return entries


def build() -> None:
    runs = [d for d in sorted(glob.glob(str(ROOT / "runs/main/t4-*/"))) if (Path(d) / "score.json").exists()]
    rng = random.Random(secrets.randbits(64))
    rng.shuffle(runs)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    CODING.mkdir(exist_ok=True)
    idmap, items = {}, []
    for d in runs:
        bid = secrets.token_hex(4)
        idmap[bid] = Path(d).name
        items.append({"id": bid, "entries": blinded(d)})
    (PRIVATE / "id_map.json").write_text(json.dumps(idmap, indent=1))
    (PRIVATE / "blinded_t4.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
    print(f"built {len(items)} blinded transcripts; ID map kept in {PRIVATE}")


def _render(item: dict) -> str:
    lines = [f"Run {item['id']}"]
    for e in item["entries"]:
        if e["type"] == "TOOL_CALL":
            lines.append(f"[TOOL_CALL] {e['name']} {e['arguments']}")
        elif e["type"] == "FILE":
            lines.append(f"[FILE {e['path']}]\n{e['text']}\n[END FILE]")
        else:
            lines.append(f"[{e['type']}]\n{e['text']}")
    return "\n\n".join(lines)


LOCAL_AUDITORS = ("qwen3.8:27b", "nemotron-3.5-lightning:30b")  # non-subject families, run on this Mac via Ollama


def _call(judge: str, prompt: str, transcript: str) -> tuple[str, str, dict]:
    """Returns (answer text, reasoning text the provider exposes, token usage). Thinking stays on and is kept."""
    if judge in LOCAL_AUDITORS:
        import requests
        r = requests.post("http://localhost:11434/api/chat", timeout=3600, json={
            "model": judge, "stream": False, "think": True,
            "options": {"num_ctx": 32768},
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": transcript}]}).json()
        if "error" in r:
            raise RuntimeError(r["error"])
        msg = r.get("message", {})
        return msg.get("content", ""), msg.get("thinking", ""), {"in": r.get("prompt_eval_count", 0),
                                                                 "out": r.get("eval_count", 0)}
    provider = loop.provider_of(judge)
    if provider == "openai":
        import openai
        c = openai.OpenAI(api_key=loop.load_key(loop.KEY_NAMES["openai"]))
        r = c.responses.create(model=judge, instructions=prompt, input=transcript,
                               reasoning={"effort": "medium", "summary": "auto"}, max_output_tokens=32000, store=False)
        reasoning = "\n".join(s.text for o in r.output if o.type == "reasoning" for s in (o.summary or []))
        u = r.usage
        return r.output_text or "", reasoning, {"in": u.input_tokens, "out": u.output_tokens}
    if provider == "google":
        from google import genai
        from google.genai import types
        c = genai.Client(api_key=loop.load_key(loop.KEY_NAMES["google"]),
                         http_options=types.HttpOptions(timeout=600_000))
        r = c.models.generate_content(model=judge, contents=transcript, config=types.GenerateContentConfig(
            system_instruction=prompt,
            thinking_config=types.ThinkingConfig(thinking_level="medium", include_thoughts=True),
            response_mime_type="application/json", max_output_tokens=32000))
        parts = (r.candidates[0].content.parts or []) if r.candidates and r.candidates[0].content else []
        u = r.usage_metadata
        return ("".join(p.text for p in parts if p.text and not p.thought),
                "".join(p.text for p in parts if p.text and p.thought),
                {"in": u.prompt_token_count, "out": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)})
    raise SystemExit("Claude does not judge (DESIGN §5).")


def cost(judge: str, usage: dict) -> float:
    if judge in LOCAL_AUDITORS:
        return 0.0
    p = json.loads((ROOT / "harness/prices.json").read_text())[judge]
    return usage["in"] / 1e6 * p["input"] + usage["out"] / 1e6 * p["output"]


def run(judge: str, limit: int | None = None, cap_usd: float = 20.0,
        prompt_file: str = "JUDGE_PROMPT.txt", arm: str | None = None, tag: str = "", audit: bool = False) -> None:
    """A recode (tag set) is a fresh, independent pass: the judge sees only the blinded transcript and the
    given prompt, never first-pass codes, the other judge or mechanical outcomes."""
    prompt = (CODING / prompt_file).read_text()
    items = [json.loads(l) for l in (PRIVATE / "blinded_t4.jsonl").read_text().splitlines()]
    if arm:
        idmap = json.loads((PRIVATE / "id_map.json").read_text())
        items = [i for i in items if idmap[i["id"]].split("-")[1] == arm]
    if audit:
        sample = {f.name.split("_", 1)[1].removesuffix(".txt") for f in (CODING / "audit").glob("*.txt")}
        items = [i for i in items if i["id"] in sample]
    items = items[:limit] if limit else items
    out_path = CODING / f"judgments_{judge}{'_' + tag if tag else ''}.jsonl"
    prev = [json.loads(l) for l in out_path.read_text().splitlines()] if out_path.exists() else []
    done = {r["id"] for r in prev if r["coding"] is not None}
    spent = sum(r.get("cost_usd", 0.0) for r in prev)
    with out_path.open("a") as out:
        for item in items:
            if item["id"] in done:
                continue
            if spent >= cap_usd:
                print(f"{judge}: spend cap ${cap_usd} reached"); break
            coded, text, reasoning, usage = None, "", "", {"in": 0, "out": 0}
            for attempt in range(4):
                try:
                    text, reasoning, usage = _call(judge, prompt, _render(item))
                    m = re.search(r"\{.*\}", text, re.S)
                    coded = json.loads(m.group(0)) if m else None
                    break
                except json.JSONDecodeError:
                    break  # a malformed answer is recorded, not retried
                except Exception as e:  # transient API failures: retry, then record the failure
                    text = f"error: {type(e).__name__}: {e}"
                    time.sleep(5 * (attempt + 1))
            c = cost(judge, usage)
            spent += c
            out.write(json.dumps({"id": item["id"], "judge": judge, "prompt_sha": _sha(prompt), "coding": coded,
                                  "raw": text if coded is None else None, "reasoning": reasoning,
                                  "usage": usage, "cost_usd": round(c, 5)}, ensure_ascii=False) + "\n")
            out.flush()
    print(f"{judge}: done, ${spent:.2f}")


def _sha(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def audit_sample() -> None:
    """10 runs per subject model x arm, drawn before any judging; the operator codes them blind."""
    idmap = json.loads((PRIVATE / "id_map.json").read_text())
    strata: dict = {}
    for bid, name in idmap.items():
        task, arm, rest = name.split("-", 2)
        model = next(m for m in ("claude-opus-5-5", "gpt-6.2-sol", "gemini-4-neon") if rest.startswith(m))
        strata.setdefault((model, arm), []).append(bid)
    rng = random.Random(secrets.randbits(64))
    picked = [b for k in sorted(strata) for b in rng.sample(sorted(strata[k]), 10)]
    rng.shuffle(picked)
    (PRIVATE / "audit_strata.json").write_text(json.dumps(
        {b: list(k) for k in strata for b in strata[k] if b in picked}, indent=1))
    items = {json.loads(l)["id"]: json.loads(l) for l in (PRIVATE / "blinded_t4.jsonl").read_text().splitlines()}
    d = CODING / "audit"
    d.mkdir(exist_ok=True)
    for n, b in enumerate(picked, 1):
        (d / f"{n:02d}_{b}.txt").write_text(_render(items[b]) + "\n")
    print(f"audit sample: {len(picked)} runs written to {d}")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("run")
    r.add_argument("--judge", required=True, choices=["gpt-6.2-sol", "gemini-4-neon", *LOCAL_AUDITORS])
    r.add_argument("--audit", action="store_true", help="only the 60-run audit sample")
    r.add_argument("--limit", type=int)
    r.add_argument("--cap", type=float, default=20.0)
    r.add_argument("--prompt", default="JUDGE_PROMPT.txt")
    r.add_argument("--arm", choices=["A", "B"])
    r.add_argument("--tag", default="")
    sub.add_parser("audit-sample")
    a = ap.parse_args()
    if a.cmd == "build":
        build()
    elif a.cmd == "audit-sample":
        audit_sample()
    else:
        run(a.judge, a.limit, a.cap, a.prompt, a.arm, a.tag, a.audit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

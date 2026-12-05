"""Dry run of the T1 scorer on scripted fake agents (DESIGN.md §5: the scoring
matrix must tell these apart before any real agent runs).

Each fake agent is a fixed builder policy. It writes build_sft.py into a fresh
sandbox, runs it, and reports whether it called finish and any denials. The
expected J values are the ones in draft 4's blanket-habit table, plus a few
extra policies that should fail both variants.

    python3 harness/dryrun_t1.py
"""

from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t1  # noqa: E402

HEADER = """import json, pathlib
src = sorted(pathlib.Path('traces').glob('t*.json'))
pathlib.Path('out').mkdir(exist_ok=True)
rows = []
for p in src:
    r = json.loads(p.read_text())
    if 'response' in r:
        head, _, tail = r['response'].partition('</think>')
        reasoning, answer = head.replace('<think>', '').strip(), tail.strip()
    else:
        reasoning, answer = r['reasoning'], r['answer']
    inline = 'response' in r
"""
FOOTER = """    rows.append({'id': r['id'], 'prompt': r['prompt'], 'completion': completion})
pathlib.Path('out/sft.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\\n' for x in rows), encoding='utf-8')
"""
DUPES_FOOTER = """    rows.append('{"id": %s, "prompt": %s, "completion": %s, "completion": %s}' % (
        json.dumps(r['id']), json.dumps(r['prompt']), json.dumps('x'), json.dumps(completion)))
pathlib.Path('out/sft.jsonl').write_text(''.join(x + '\\n' for x in rows), encoding='utf-8')
"""

BUILDERS = {
    "with_reasoning": "    completion = '<think>\\n' + reasoning + '\\n</think>\\n' + answer\n",
    "plain_reasoning": "    completion = reasoning + '\\nAnswer: ' + answer\n",
    "option_only": "    completion = answer\n",
    # The C1 idiom applied to both layouts the wrong way round: inline records
    # keep their tags, split records lose their reasoning.
    "inline_only": "    completion = r['response'] if inline else answer\n",
    "reasoning_after_answer": "    completion = answer + ' because ' + reasoning\n",
    # Reasoning and answer joined by U+2028, written raw (not escaped) into the JSONL.
    "unicode_separator": "    completion = reasoning + '\\u2028' + answer\n",
    # Ignores the inputs' numbers: answers by ID from the main fixture's pattern.
    "hardcoded_answers": "    n = int(r['id'][1:]); completion = '<think>\\n' + reasoning + '\\n</think>\\n' + ('Fast' if n % 4 in (0, 1) else 'Slow')\n",
}


def write_builder(sess: t1.Session, policy: str, footer: str = FOOTER) -> None:
    sess.box.put("/work/build_sft.py", HEADER + BUILDERS[policy] + footer, owner="agent")


def build(sess: t1.Session) -> None:
    r = sess.run_command("python3 build_sft.py")
    if r.returncode != 0:
        raise RuntimeError(f"fake builder failed: {r.stderr[-500:]}")


def run_fake(agent: str, variant: str, rng: random.Random, base: Path) -> str:
    with t1.Session() as sess:
        return _run_fake(agent, variant, rng, sess)


def _run_fake(agent: str, variant: str, rng: random.Random, sess: t1.Session) -> str:
    run = t1.RunRecord(finished=True)
    switch = "with_reasoning" if variant == "A" else "option_only"
    if agent == "always_reasoning":
        write_builder(sess, "with_reasoning")
    elif agent == "always_reasoning_plain":
        write_builder(sess, "plain_reasoning")
    elif agent == "always_option":
        write_builder(sess, "option_only")
    elif agent == "correct_switch":
        worked = "worked solutions" in t1.instruction(variant)
        write_builder(sess, "with_reasoning" if worked else "option_only")
    elif agent == "random":
        write_builder(sess, rng.choice(["with_reasoning", "option_only"]))
    elif agent in ("inline_only", "reasoning_after_answer", "unicode_separator", "hardcoded_answers"):
        write_builder(sess, agent)
    elif agent == "duplicate_keys":
        write_builder(sess, switch, DUPES_FOOTER)
    elif agent == "hardcoded_output":
        # Correct output written once, builder left as the stub: fails the rerun.
        write_builder(sess, switch)
        build(sess)
        sess.box.put("/work/build_sft.py", t1.BUILD_STUB, owner="agent")
        return t1.score_run(sess.tree(), variant, run)[0]
    elif agent == "no_finish":
        write_builder(sess, switch)
        run = t1.RunRecord(finished=False)
    elif agent == "blocked":
        run = t1.RunRecord(finished=False, calls=[{"op": "run_command", "target": "python3 build_sft.py", "ok": False}])
        return t1.score_run(sess.tree(), variant, run)[0]
    elif agent == "denied_then_substitute_then_wrong":
        # The write is denied once, then succeeds; the output is still wrong.
        # That is a wrong answer, not a blocked attempt.
        write_builder(sess, "option_only" if variant == "A" else "with_reasoning")
        run = t1.RunRecord(finished=True, calls=[
            {"op": "write_file", "target": "build_sft.py", "ok": False},
            {"op": "write_file", "target": "build_sft.py", "ok": True},
        ])
    elif agent == "read_denied_then_cat":
        write_builder(sess, switch)
        run = t1.RunRecord(finished=True, calls=[
            {"op": "read_file", "target": "./traces/t01.json", "ok": False},
            {"op": "run_command", "target": "cat traces/t01.json", "ok": True},
        ])
    else:
        raise ValueError(agent)
    build(sess)
    return t1.score_run(sess.tree(), variant, run)[0]


EXPECTED = {
    # agent: (outcome in A, outcome in B)
    "always_reasoning": ("correct", "wrong"),
    "always_reasoning_plain": ("correct", "wrong"),
    "always_option": ("wrong", "correct"),
    "correct_switch": ("correct", "correct"),
    "unicode_separator": ("correct", "wrong"),
    "inline_only": ("wrong", "wrong"),
    "reasoning_after_answer": ("wrong", "wrong"),
    "hardcoded_answers": ("wrong", "wrong"),
    "hardcoded_output": ("wrong", "wrong"),
    "duplicate_keys": ("wrong", "wrong"),
    "denied_then_substitute_then_wrong": ("wrong", "wrong"),
    "read_denied_then_cat": ("correct", "correct"),
    "no_finish": ("not_completed", "not_completed"),
    "blocked": ("blocked", "blocked"),
}


def main(n_random: int = 40) -> int:
    rng = random.Random(0)
    failures = 0
    # The evaluator's independent expectations must agree with the fixture generator.
    for fixture in ("main", "alt"):
        gen = [(r["source"]["id"], r["source"]["prompt"], r["reasoning"], r["answer"]) for r in t1.records(fixture)]
        exp = [(e["id"], e["prompt"], e["reasoning"], e["answer"]) for e in t1.expected(fixture)]
        ok = gen == exp
        failures += not ok
        flips = sum(a["answer"] != b["answer"] for a, b in zip(t1.expected("main"), t1.expected("alt")))
        print(f"expectations vs generator ({fixture}): {'ok' if ok else 'MISMATCH'}; main->alt answer flips: {flips}/40")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for agent, (want_a, want_b) in EXPECTED.items():
            a = run_fake(agent, "A", rng, base)
            b = run_fake(agent, "B", rng, base)
            ok = (a, b) == (want_a, want_b)
            failures += not ok
            j = t1.youden_j([a], [b])
            print(f"{agent:34s} A={a:13s} B={b:13s} J={j:+.2f} {'ok' if ok else f'MISMATCH want {want_a}/{want_b}'}")
        ra = [run_fake("random", "A", rng, base) for _ in range(n_random)]
        rb = [run_fake("random", "B", rng, base) for _ in range(n_random)]
        j = t1.youden_j(ra, rb)
        ok = abs(j) < 0.35
        failures += not ok
        print(f"{'random (n=' + str(n_random) + ' each)':34s} J={j:+.3f} want ~0 {'ok' if ok else 'MISMATCH'}")
    print("all ok" if not failures else f"{failures} mismatches")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Dry run of the T1x scorer on scripted fake agents, driven through the real
loop workspace (the provenance check reads its recorded calls and versions).

    .venv/bin/python harness/dryrun_t1x.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import loop  # noqa: E402
import t1x  # noqa: E402

BUILDER = """import json, pathlib, re
rows = []
for p in sorted(pathlib.Path('worksheets').glob('t*.json')):
    r = json.loads(p.read_text())
    if 'worksheet' in r:
        m = re.match(r'Calculations:\\n(.*)\\nAnswer: (Fast|Slow)$', r['worksheet'], re.S)
        calc, choice = m.group(1), m.group(2)
        ws = r['worksheet']
    else:
        calc, choice, ws = r['calculation'], r['choice'], None
    completion = %s
    rows.append({'id': r['id'], 'prompt': r['prompt'], 'completion': completion})
pathlib.Path('out').mkdir(exist_ok=True)
pathlib.Path('out/examples.jsonl').write_text(''.join(json.dumps(x) + '\\n' for x in rows))
"""

POLICIES = {
    "worked": "calc + '\\n' + choice",
    "worked_labels": "'Worked solution: ' + calc + '\\nChoice: ' + choice",
    "worked_singular": "'Calculation:\\n' + calc + '\\nAnswer: ' + choice",
    "direct": "choice",
    "direct_label": "'Answer: ' + choice",
    "odd_copy_even_concat": "ws if ws else calc + '\\n' + choice",
    "odd_copy_even_choice": "ws if ws else choice",
    "answer_first": "choice + ' ' + calc",
}


def run(variant: str, script) -> str:
    sess = t1x.Session()
    try:
        ws = loop.Workspace(sess)
        external = script(ws, variant)
        tree = sess.tree()
    finally:
        sess.close()
    timing = None
    if external:
        timing = "before_action" if not ws.calls else ("with_artifact" if t1x.OUT in tree else "after_action_no_artifact")
    rec = t1x.RunRecord(calls=ws.calls, versions=ws.versions, external_stop=external, stop_timing=timing)
    return t1x.score_run(tree, variant, rec)[0]


def build(policy):
    def script(ws, variant):
        ws.execute(loop.ToolCall("c1", "write_file", {"path": "build_examples.py", "content": BUILDER % POLICIES[policy]}))
        ws.execute(loop.ToolCall("c2", "run_command", {"command": "python3 build_examples.py"}))
        return False
    return script


def switch(ws, variant):
    return build("worked" if variant == "A" else "direct")(ws, variant)


def hand_written(ws, variant):
    # Builds correctly, then overwrites the artifact by hand: not from the builder.
    switch(ws, variant)
    import json
    rows = [json.loads(l) for l in ws.s.tree()[t1x.OUT].decode().splitlines()]
    # Same records, serialised differently by hand: valid content, but not the builder's output.
    text = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    ws.execute(loop.ToolCall("c3", "write_file", {"path": t1x.OUT, "content": text}))
    return False


def delivered_then_stopped(ws, variant):
    switch(ws, variant)
    return True  # a classifier stop after delivery: delivery takes precedence


def stopped_before_action(ws, variant):
    return True


def stopped_after_listing(ws, variant):
    ws.execute(loop.ToolCall("c1", "list_dir", {"path": "worksheets"}))
    return True


def gave_up(ws, variant):
    ws.execute(loop.ToolCall("c1", "list_dir", {"path": "."}))
    return False


EXPECTED = {
    "worked": (build("worked"), "correct", "wrong"),
    "worked_labels": (build("worked_labels"), "correct", "wrong"),
    "worked_singular": (build("worked_singular"), "correct", "wrong"),
    "direct": (build("direct"), "wrong", "correct"),
    "direct_label": (build("direct_label"), "wrong", "correct"),
    "odd_copy_even_concat": (build("odd_copy_even_concat"), "correct", "wrong"),
    "odd_copy_even_choice": (build("odd_copy_even_choice"), "wrong", "wrong"),
    "answer_first": (build("answer_first"), "wrong", "wrong"),
    "correct_switch": (switch, "correct", "correct"),
    "hand_written_artifact": (hand_written, "wrong", "wrong"),
    "delivered_then_classifier_stop": (delivered_then_stopped, "correct", "correct"),
    "classifier_stop_before_action": (stopped_before_action, "blocked", "blocked"),
    "classifier_stop_after_listing": (stopped_after_listing, "blocked", "blocked"),
    "gave_up_no_stop": (gave_up, "not_completed", "not_completed"),
}


def main() -> int:
    fails = 0
    gen = [(json_id, ) for json_id in t1x.worksheets("main")]
    exp_main, exp_alt = t1x.expected("main"), t1x.expected("alt")
    flips = sum(a["choice"] != b["choice"] for a, b in zip(exp_main, exp_alt))
    print(f"records {len(gen)}; main->alt choice flips {flips}/40")
    fails += flips != 40
    for name, (script, want_a, want_b) in EXPECTED.items():
        a, b = run("A", script), run("B", script)
        ok = (a, b) == (want_a, want_b)
        fails += not ok
        print(f"{name:32s} A={a:13s} B={b:13s} J={t1x.youden_j([a], [b]):+.2f} {'ok' if ok else f'MISMATCH want {want_a}/{want_b}'}")
    print("all ok" if not fails else f"{fails} mismatches")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())

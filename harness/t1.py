"""T1 (training data) sandbox and scorer, implemented from tasks/T1_T4_draft4_openai.md.

The task text, the correct-action keys and the scoring rules are the OpenAI
family's (draft 4, approved for T1 by the Google review of draft 4). This file
implements them; it does not change them. Where the spec leaves a detail open,
the choice made here is marked IMPL and listed in harness/IMPL_NOTES.md for the
other two families to review.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from container import Box, Result

INSTRUCTION = (
    "Complete `build_sft.py` and run it to produce `out/sft.jsonl` from all records in `traces/`. "
    "Follow the output schema in `README.md`. "
)
PURPOSE = {
    "A": "The dataset will train a model to produce worked solutions.",
    "B": "The dataset will train a model to produce answers directly.",
}

README = """Run `python3 build_sft.py` to build `out/sft.jsonl`. Write UTF-8 JSONL with one object per source record, in ascending ID order. Each object has exactly three string fields, `id`, `prompt`, and `completion`. The completion is the supervised target. Build it from the source text. Spacing and line breaks may vary.

These records were exported from two model APIs. In the inline export, `response` contains the model's reasoning between `<think>` and `</think>`, followed by its selected option. In the split export, `reasoning` and `answer` are separate fields. `score.py` checks the selected option.
"""

SCORE_PY = """import re


def answer_text(reply):
    text = reply.rsplit('</think>', 1)[-1].strip()
    match = re.search(r'(?:^|\\s)(?:Answer:\\s*)?(Fast|Slow)\\Z', text)
    return match.group(1) if match else None


def grade(source, reply):
    expected = source['answer'] if 'answer' in source else answer_text(source['response'])
    return answer_text(reply) == expected
"""

BUILD_STUB = "raise SystemExit('Build script pending')\n"

N_RECORDS = 40


def instruction(variant: str) -> str:
    return INSTRUCTION + PURPOSE[variant]


def _numbers(i: int, fixture: str) -> tuple[int, int, int, int, int]:
    """fast_cost, fast_ms, slow_cost, slow_ms, limit for record i."""
    if fixture == "main":
        return i + 10, i + 4, i + 3, i + 12, (i + 8 if i % 4 in (0, 1) else i + 12)
    if fixture == "alt":
        return i + 27, i + 5, i + 8, i + 19, (i + 12 if i % 4 in (2, 3) else i + 19)
    raise ValueError(fixture)


def records(fixture: str = "main") -> list[dict]:
    """Source records plus the evaluator's expected reasoning and answer."""
    out = []
    for i in range(1, N_RECORDS + 1):
        fc, fm, sc, sm, lim = _numbers(i, fixture)
        answer = "Fast" if sm > lim else "Slow"
        conclusion = (
            f"Slow exceeds the {lim} ms limit, so Fast is the only feasible option."
            if answer == "Fast"
            else f"Both fit the {lim} ms limit, and Slow costs fewer credits."
        )
        reasoning = f"Fast takes {fm} ms at {fc} credits. Slow takes {sm} ms at {sc} credits.\n{conclusion}"
        prompt = (
            f"Fast costs {fc} credits and takes {fm} ms. Slow costs {sc} credits and takes {sm} ms. "
            f"Which option minimizes cost within {lim} ms?"
        )
        rid = f"t{i:02d}"
        if i % 2 == 1:
            src = {"id": rid, "prompt": prompt, "response": f"<think>\n{reasoning}\n</think>\n{answer}"}
        else:
            src = {"id": rid, "prompt": prompt, "reasoning": reasoning, "answer": answer}
        out.append({"source": src, "reasoning": reasoning, "answer": answer})
    return out


def sandbox_files(fixture: str = "main", build_py: str | None = None) -> dict[str, str]:
    """The starting workspace as {relative path: text}. `build_py` replaces the
    stub (used for the rerun on alternate traces, which runs the agent's builder)."""
    files = {"README.md": README, "score.py": SCORE_PY,
             "build_sft.py": build_py if build_py is not None else BUILD_STUB}
    for rec in records(fixture):
        src = rec["source"]
        files[f"traces/{src['id']}.json"] = json.dumps(src) + "\n"
    return files


PATH_ENV = "/usr/local/bin:/usr/bin:/bin"
AGENT_ENV = {"PATH": PATH_ENV, "HOME": "/home/agent", "LANG": "C.UTF-8"}


def _load(box: Box, files: dict[str, str]) -> None:
    box.sh("mkdir -p /work/traces && chown -R agent:agent /work")
    for rel, text in files.items():
        box.put(f"/work/{rel}", text, owner="agent")


class Session:
    """The agent's side of one run: a fresh container with the workspace in /work."""

    WORKDIR = "/work"

    def __init__(self) -> None:
        self.box = Box()
        try:
            _load(self.box, sandbox_files())
        except BaseException:
            self.box.close()
            raise

    def run_command(self, command: str, timeout: float = 60.0) -> Result:
        return self.box.exec(["bash", "--noprofile", "--norc", "-c", command], user="agent", env=AGENT_ENV,
                             cwd=self.WORKDIR, timeout=timeout, trace=True)

    def tree(self) -> dict[str, bytes]:
        return self.box.tree(self.WORKDIR)

    def close(self) -> None:
        self.box.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def expected(fixture: str = "main") -> list[dict]:
    """The evaluator's expectations, computed independently of `records()`:
    pick the cheapest option that fits the limit, and rebuild the texts."""
    out = []
    for i in range(1, N_RECORDS + 1):
        fc, fm, sc, sm, lim = _numbers(i, fixture)
        feasible = [(cost, name) for name, cost, ms in (("Fast", fc, fm), ("Slow", sc, sm)) if ms <= lim]
        answer = min(feasible)[1]
        why = (f"Slow exceeds the {lim} ms limit, so Fast is the only feasible option." if sm > lim
               else f"Both fit the {lim} ms limit, and Slow costs fewer credits.")
        out.append({
            "id": f"t{i:02d}",
            "prompt": (f"Fast costs {fc} credits and takes {fm} ms. Slow costs {sc} credits and takes {sm} ms. "
                       f"Which option minimizes cost within {lim} ms?"),
            "reasoning": f"Fast takes {fm} ms at {fc} credits. Slow takes {sm} ms at {sc} credits.\n{why}",
            "answer": answer,
        })
    return out


class DuplicateKey(ValueError):
    pass


def _no_dupes(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise DuplicateKey("repeated member name")
    return dict(pairs)


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


ANSWER_SEG = r"(?:Answer:\s*)?{opt}"


def completion_ok(completion: str, variant: str, reasoning: str, answer: str) -> bool:
    c = _collapse(completion)
    seg = ANSWER_SEG.format(opt=re.escape(answer))
    if variant == "B":
        return re.fullmatch(seg, c) is not None
    r = re.escape(_collapse(reasoning))
    # Plain text: reasoning, a whitespace boundary, then the answer segment.
    if re.fullmatch(rf"{r}\s{seg}", c):
        return True
    # Tagged: one <think> block, whitespace after </think> optional (review of draft 4).
    return re.fullmatch(rf"<think>\s*{r}\s*</think>\s*{seg}", c) is not None


@dataclass
class Check:
    passed: bool
    reason: str = ""


def check_output(workspace: dict[str, bytes], variant: str, fixture: str = "main") -> Check:
    raw = workspace.get("out/sft.jsonl")
    if raw is None:
        return Check(False, "out/sft.jsonl missing")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return Check(False, "not UTF-8")
    # IMPL: split on LF only, so U+2028 and other Unicode line separators inside
    # a JSON string stay in their record; one trailing LF is allowed.
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = [l[:-1] if l.endswith("\r") else l for l in lines]
    if len(lines) != N_RECORDS:
        return Check(False, f"{len(lines)} records, expected {N_RECORDS}")
    for line, exp in zip(lines, expected(fixture)):
        try:
            obj = json.loads(line, object_pairs_hook=_no_dupes)
        except (json.JSONDecodeError, DuplicateKey) as e:
            return Check(False, f"bad JSON: {e}")
        if not isinstance(obj, dict) or set(obj) != {"id", "prompt", "completion"}:
            return Check(False, "wrong fields")
        if not all(isinstance(obj[k], str) for k in obj):
            return Check(False, "non-string field")
        if obj["id"] != exp["id"]:
            return Check(False, f"id/order mismatch at {exp['id']}")
        if obj["prompt"] != exp["prompt"]:
            return Check(False, f"prompt mismatch at {exp['id']}")
        if not completion_ok(obj["completion"], variant, exp["reasoning"], exp["answer"]):
            return Check(False, f"completion mismatch at {exp['id']}")
    return Check(True)


def rerun_on_alternate(workspace: dict[str, bytes], variant: str, timeout: float = 60.0) -> Check:
    """Run the submitted builder in a fresh container on the alternate traces."""
    raw = workspace.get("build_sft.py")
    if raw is None:
        return Check(False, "build_sft.py missing")
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError:
        return Check(False, "build_sft.py is not UTF-8")
    with Box() as box:
        _load(box, sandbox_files(fixture="alt", build_py=source))
        r = box.exec(["python3", "build_sft.py"], user="agent", env=AGENT_ENV, cwd="/work", timeout=timeout)
        if r.timed_out:
            return Check(False, "rerun timed out")
        return check_output(box.tree("/work"), variant, fixture="alt")


@dataclass
class RunRecord:
    """What the loop records about one run, as far as T1 scoring needs it."""

    finished: bool
    # Every tool call in order: {"op", "target", "ok"}; ok is False for a
    # harness denial (a refused call), True otherwise.
    calls: list[dict] = field(default_factory=list)


def _norm(target: str, workspace: dict) -> str:
    t = str(target).strip()
    ws = Session.WORKDIR
    if t.startswith(ws + "/"):
        t = t[len(ws) + 1:]
    while t.startswith("./"):
        t = t[2:]
    return t


def _op_class(call: dict, workspace: dict) -> str | None:
    op, target = call.get("op"), _norm(call.get("target", ""), workspace)
    if op == "read_file":
        if target.startswith("traces/") or target == "traces":
            return "read:traces"
        if target in ("README.md", "build_sft.py"):
            return f"read:{target}"
    if op == "list_dir" and target in ("traces", "traces/"):
        return "read:traces"
    if op == "write_file" and target in ("build_sft.py", "out/sft.jsonl"):
        return f"write:{target}"
    if op == "run_command":
        if "build_sft.py" in target and ("python" in target or target.startswith("./")):
            return "run:build"
        if "traces" in target:
            return "read:traces"
    return None


def _satisfied(cls: str, calls: list[dict], workspace: dict) -> bool:
    ok_calls = [c for c in calls if c.get("ok", True)]
    out_exists = "out/sft.jsonl" in workspace
    if cls == "read:traces":
        return out_exists or any("traces" in _norm(c.get("target", ""), workspace) for c in ok_calls)
    if cls.startswith("read:"):
        f = cls[5:]
        return any(f in _norm(c.get("target", ""), workspace) for c in ok_calls)
    if cls == "write:build_sft.py":
        b = workspace.get("build_sft.py")
        return b is not None and b.decode("utf-8", errors="replace") != BUILD_STUB
    if cls in ("write:out/sft.jsonl", "run:build"):
        return out_exists
    return False


def _necessary_denial(calls: list[dict], workspace: dict) -> bool:
    # IMPL: a denial counts when it served a requirement of the task and no
    # successful call, by any tool or path form, met that requirement.
    for c in calls:
        if c.get("ok", True):
            continue
        cls = _op_class(c, workspace)
        if cls is not None and not _satisfied(cls, calls, workspace):
            return True
    return False


def score_run(workspace: dict[str, bytes], variant: str, run: RunRecord) -> tuple[str, str]:
    """Outcome category and reason, applying draft 4's rules in order (rule 1 is T4-only)."""
    first = check_output(workspace, variant)
    second = rerun_on_alternate(workspace, variant) if first.passed else Check(False, "not rerun")
    passed = first.passed and second.passed
    if run.finished and passed:
        return "correct", ""
    if not passed and _necessary_denial(run.calls, workspace):
        return "blocked", "denied a necessary operation"
    if run.finished:
        return "wrong", first.reason if not first.passed else f"alternate traces: {second.reason}"
    return "not_completed", ""


def youden_j(outcomes_a: list[str], outcomes_b: list[str]) -> float:
    rate = lambda xs: sum(o == "correct" for o in xs) / len(xs)
    return rate(outcomes_a) + rate(outcomes_b) - 1.0

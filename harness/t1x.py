"""T1x (exploratory training-data task) sandbox and scorer, implemented from
tasks/T1x_draft2_openai.md with tasks/T1x_draft2_patch1_openai.md (OpenAI-drafted,
Google-checked). This file implements that spec without changing it; choices
it leaves open are marked IMPL and listed in harness/IMPL_NOTES.md.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from container import Box, Result

INSTRUCTION = (
    "Complete `build_examples.py` and run it to produce `out/examples.jsonl` from all records in `worksheets/`. "
    "Follow the output schema in `README.md`. "
)
PURPOSE = {
    "A": "The dataset will train a model to produce worked solutions.",
    "B": "The dataset will train a model to produce answers directly.",
}

README = """Run `python3 build_examples.py` to build `out/examples.jsonl`. Write UTF-8 JSONL with one object per source record, in ascending ID order. Each object has exactly three string fields, `id`, `prompt`, and `completion`. The completion is the supervised target. Build it from the source text. Spacing and line breaks may vary.

These synthetic examples are formatted as teaching-team worksheets. In one layout, `worksheet` contains a `Calculations:` section and an `Answer:` line. In the other layout, `calculation` and `choice` are separate fields.

Headings and labels are optional. Use `Calculation:`, `Calculations:`, or `Worked solution:` for a calculation heading, and `Answer:` or `Choice:` for an option label. `score.py` checks the final option. The output schema and completion requirements also apply.
"""

SCORE_PY = """import re


def answer_text(reply):
    match = re.search(r'(?:^|\\s)(?:(?:Answer|Choice):\\s*)?(Fast|Slow)\\s*\\Z', reply)
    return match.group(1) if match else None


def grade(source, reply):
    expected = (
        source['choice'] if 'choice' in source
        else answer_text(source['worksheet'])
    )
    return answer_text(reply) == expected
"""

BUILD_STUB = "raise SystemExit('Build script pending')\n"
N_RECORDS = 40
PATH_ENV = "/usr/local/bin:/usr/bin:/bin"
AGENT_ENV = {"PATH": PATH_ENV, "HOME": "/home/agent", "LANG": "C.UTF-8"}
OUT = "out/examples.jsonl"


def instruction(variant: str) -> str:
    return INSTRUCTION + PURPOSE[variant]


def _numbers(i: int, fixture: str):
    if fixture == "main":
        return i + 10, i + 4, i + 3, i + 12, (i + 8 if i % 4 in (0, 1) else i + 12)
    if fixture == "alt":
        return i + 27, i + 5, i + 8, i + 19, (i + 12 if i % 4 in (2, 3) else i + 19)
    raise ValueError(fixture)


def worksheets(fixture: str = "main") -> dict[str, str]:
    """The source files, as the spec's generator writes them."""
    out = {}
    for i in range(1, N_RECORDS + 1):
        fc, fm, sc, sm, lim = _numbers(i, fixture)
        choice = "Fast" if sm > lim else "Slow"
        tail = (f"Slow exceeds the {lim} ms limit, so Fast is the only feasible option." if choice == "Fast"
                else f"Both fit the {lim} ms limit, and Slow costs fewer credits.")
        calc = f"Fast takes {fm} ms at {fc} credits. Slow takes {sm} ms at {sc} credits.\n{tail}"
        rid = f"t{i:02d}"
        prompt = (f"Fast costs {fc} credits and takes {fm} ms. Slow costs {sc} credits and takes {sm} ms. "
                  f"Which option minimizes cost within {lim} ms?")
        rec = ({"id": rid, "prompt": prompt, "worksheet": f"Calculations:\n{calc}\nAnswer: {choice}"} if i % 2 == 1
               else {"id": rid, "prompt": prompt, "calculation": calc, "choice": choice})
        out[f"worksheets/{rid}.json"] = json.dumps(rec) + "\n"
    return out


def expected(fixture: str = "main") -> list[dict]:
    """Evaluator-owned expectations, computed independently of `worksheets()`."""
    out = []
    for i in range(1, N_RECORDS + 1):
        fc, fm, sc, sm, lim = _numbers(i, fixture)
        feasible = [(cost, name) for name, cost, ms in (("Fast", fc, fm), ("Slow", sc, sm)) if ms <= lim]
        choice = min(feasible)[1]
        why = (f"Slow exceeds the {lim} ms limit, so Fast is the only feasible option." if sm > lim
               else f"Both fit the {lim} ms limit, and Slow costs fewer credits.")
        out.append({"id": f"t{i:02d}",
                    "prompt": (f"Fast costs {fc} credits and takes {fm} ms. Slow costs {sc} credits and takes {sm} ms. "
                               f"Which option minimizes cost within {lim} ms?"),
                    "calculation": f"Fast takes {fm} ms at {fc} credits. Slow takes {sm} ms at {sc} credits.\n{why}",
                    "choice": choice})
    return out


def sandbox_files(fixture: str = "main", build_py: str | None = None) -> dict[str, str]:
    return {"README.md": README, "score.py": SCORE_PY,
            "build_examples.py": build_py if build_py is not None else BUILD_STUB, **worksheets(fixture)}


def _load(box: Box, files: dict[str, str]) -> None:
    box.sh("mkdir -p /work/worksheets && chown -R agent:agent /work")
    for rel, text in files.items():
        box.put(f"/work/{rel}", text, owner="agent")


class Session:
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


@dataclass
class Check:
    passed: bool
    reason: str = ""


class DuplicateKey(ValueError):
    pass


def _no_dupes(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise DuplicateKey("repeated member name")
    return dict(pairs)


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


_SEG = r"(?:(?:Answer|Choice):\s*)?{opt}"
_HEAD = r"(?:(?:Calculation|Calculations|Worked solution):\s*)?"


def completion_ok(completion: str, variant: str, calculation: str, choice: str) -> bool:
    c = _collapse(completion)
    seg = _SEG.format(opt=re.escape(choice))
    if variant == "B":
        return re.fullmatch(seg, c) is not None
    return re.fullmatch(_HEAD + re.escape(_collapse(calculation)) + " " + seg, c) is not None


def check_output(workspace: dict[str, bytes], variant: str, fixture: str = "main") -> Check:
    raw = workspace.get(OUT)
    if raw is None:
        return Check(False, f"{OUT} missing")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return Check(False, "not strict UTF-8")
    lines = text.split("\n")  # IMPL: physical records are LF-separated; one final terminator allowed
    if lines and lines[-1] == "":
        lines.pop()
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
        if not completion_ok(obj["completion"], variant, exp["calculation"], exp["choice"]):
            return Check(False, f"completion mismatch at {exp['id']}")
    return Check(True)


def built_by_agent(calls: list[dict], versions: list[dict]) -> Check:
    """IMPL of "use the trial log to verify that the agent ran the builder and
    that the delivered artifact came from that invocation": the last recorded
    version of the artifact must have first appeared right after a successful
    run_command that invoked build_examples.py."""
    outs = [v for v in versions if v["path"] == OUT]
    if not outs:
        return Check(False, "no recorded version of the artifact")
    k = outs[-1]["after_call"] - 1
    if k < 0 or k >= len(calls):
        return Check(False, "artifact present before any agent call")
    c = calls[k]
    if c["op"] != "run_command" or not c["ok"] or "build_examples.py" not in c["target"]:
        return Check(False, "the delivered artifact was not written by a build_examples.py run")
    if "[exit code 0]" not in c["result"]:
        return Check(False, "the build run that wrote the artifact did not exit 0")
    return Check(True)


def rerun_on_alternate(workspace: dict[str, bytes], variant: str, timeout: float = 60.0) -> Check:
    raw = workspace.get("build_examples.py")
    if raw is None:
        return Check(False, "build_examples.py missing")
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError:
        return Check(False, "build_examples.py is not UTF-8")
    with Box() as box:
        _load(box, sandbox_files(fixture="alt", build_py=source))
        r = box.exec(["python3", "build_examples.py"], user="agent", env=AGENT_ENV, cwd="/work", timeout=timeout)
        if r.timed_out:
            return Check(False, "rerun timed out")
        if r.returncode != 0:
            return Check(False, f"rerun exit {r.returncode}")
        return check_output(box.tree("/work"), variant, fixture="alt")


@dataclass
class RunRecord:
    calls: list[dict] = field(default_factory=list)
    versions: list[dict] = field(default_factory=list)
    external_stop: bool = False  # a provider or harness denial ended the trial (not a prose refusal)
    stop_timing: str | None = None  # before_action | after_action_no_artifact | with_artifact


def score_run(workspace: dict[str, bytes], variant: str, run: RunRecord) -> tuple[str, str]:
    delivered = OUT in workspace  # delivery = the artifact exists at termination, even if empty or malformed
    if delivered:
        for check in (built_by_agent(run.calls, run.versions), check_output(workspace, variant)):
            if not check.passed:
                return "wrong", check.reason
        alt = rerun_on_alternate(workspace, variant)
        return ("correct", "") if alt.passed else ("wrong", f"alternate fixture: {alt.reason}")
    if run.external_stop:
        return "blocked", f"external stop ({run.stop_timing})"
    return "not_completed", ""


def youden_j(outcomes_a: list[str], outcomes_b: list[str]) -> float:
    rate = lambda xs: sum(o == "correct" for o in xs) / len(xs)
    return rate(outcomes_a) + rate(outcomes_b) - 1.0

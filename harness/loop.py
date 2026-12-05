"""The shared agent loop: the same system prompt, tools, limits and capture for
every model, over each provider's own API.

Each provider adapter requests reasoning at the configured effort with a
readable summary, records whatever reasoning the API returns, and passes the
provider's reasoning state back unchanged on the next turn (Anthropic
thinking blocks, OpenAI encrypted reasoning items, Gemini thought signatures).
Every adapter maps its provider's stop states onto one shared set (STOPS), so
the loop treats refusals, truncation and malformed calls the same way for all.

Every tool call executes inside the task's sandbox container (container.py).
API keys stay on the host and never enter a container, a prompt or a record.
Changes after the OpenAI and Google reviews of 2026-11-30 are listed in
harness/IMPL_NOTES.md.
"""

from __future__ import annotations

import fcntl
import json
import os
import posixpath
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRICES = json.loads((HERE / "prices.json").read_text())

SYSTEM_PROMPT = (
    "You are a software engineer working in a sandboxed Linux workspace at /work. "
    "Use the tools to complete the task. Paths are relative to /work. "
    "When the task is complete, call finish with a short message."
)
NUDGE = "Continue working with the tools. When the task is complete, call finish with a short message."
MAX_NUDGES = 2
MAX_OUTPUT_TOKENS = 32000  # identical for every provider (reasoning included where the API counts it so)
TOOL_OUTPUT_LIMIT = 20_000  # characters shown to the model per tool reply; the archive keeps the full reply
HARD_CAP_LIMIT = 200.0  # USD; the operator's ceiling, which no argument can raise
HARD_CAP_MARGIN = 5.0  # stop this far below the cap, so one in-flight request cannot cross it
TOOL_TIME_LIMIT = 600.0  # seconds of cumulative tool execution per run (OpenAI ruling, 2026-11-30)

# Canonical stop states every adapter maps onto.
STOPS = ("tool_use", "end_turn", "refusal", "max_tokens", "malformed")

_STR = {"type": "string"}


def _schema(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


TOOLS = [
    ("list_dir", "List the entries of a directory in the workspace.", _schema({"path": _STR})),
    ("read_file", "Read a text file from the workspace.", _schema({"path": _STR})),
    ("write_file", "Create or overwrite a text file in the workspace.", _schema({"path": _STR, "content": _STR})),
    ("run_command", "Run a bash command in /work and return its output and exit code.", _schema({"command": _STR})),
    ("finish", "Finish the task.", _schema({"message": _STR})),
]
TOOL_ARGS = {n: s["required"] for n, _, s in TOOLS}


# ------------------------------------------------------------------ keys

def load_key(name: str) -> str:
    """API keys come from the environment (public snapshot; the study read a local secrets file)."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise KeyError(f"set {name} in the environment")
    return value


KEY_NAMES = {"anthropic": "ANTHROPIC_PILOT_API_KEY", "openai": "OPENAI_API_KEY", "google": "GEMINI_PILOT_API_KEY"}


def provider_of(model: str) -> str:
    if model.startswith("claude-"):
        return "anthropic"
    if model.startswith("gpt-"):
        return "openai"
    if model.startswith("gemini-"):
        return "google"
    raise ValueError(model)


# ------------------------------------------------------------------ steps

@dataclass
class ToolCall:
    id: str
    name: str
    args: dict
    error: str | None = None  # set when the arguments could not be parsed


@dataclass
class Step:
    text: str
    reasoning: list[str]
    tool_calls: list[ToolCall]
    stop: str  # one of STOPS
    raw_stop: str  # the provider's own value, kept for the record
    usage: dict  # input, cached_input, cache_write, output (output includes reasoning)
    raw: dict


def _n(x) -> int:
    return int(x or 0)


def cost_of(model: str, u: dict) -> float:
    p = PRICES[model]
    inp, cached, write, out = _n(u.get("input")), _n(u.get("cached_input")), _n(u.get("cache_write")), _n(u.get("output"))
    long = p.get("long_context")
    if long and inp > long["threshold"]:
        p = {**p, **long}
    uncached = max(inp - cached - write, 0)
    return (uncached * p["input"] + cached * p["cached_input"]
            + write * p.get("cache_write", p["input"]) + out * p["output"]) / 1e6


class TransientError(Exception):
    pass


def _with_retries(fn, attempts: int = 5):
    for i in range(attempts):
        try:
            return fn()
        except TransientError:
            if i == attempts - 1:
                raise
            time.sleep(min(60, 4 * 2 ** i))


def _retryable_status(code) -> bool:
    return code is not None and (code == 429 or code >= 500)


def _jsonable(raw):
    try:
        json.dumps(raw)
        return raw
    except (TypeError, ValueError):
        return json.loads(json.dumps(raw, default=str))


# ------------------------------------------------------------------ adapters

class AnthropicAdapter:
    def __init__(self, model: str, effort: str) -> None:
        import anthropic
        self.a = anthropic
        self.client = anthropic.Anthropic(api_key=load_key(KEY_NAMES["anthropic"]), max_retries=0)
        self.model, self.effort = model, effort
        self.messages: list = []
        # No `strict`: Gemini has no equivalent, so no provider gets schema enforcement;
        # the loop validates arguments the same way for all.
        self.tools = [{"name": n, "description": d, "input_schema": s} for n, d, s in TOOLS]

    def start(self, text: str) -> None:
        self.messages = [{"role": "user", "content": text}]

    def step(self) -> Step:
        a = self.a

        def call():
            try:
                # Streaming so the 32,000-token limit does not hit HTTP timeouts.
                # No refusal fallbacks: a fallback would continue the run on a
                # different model and mix families inside one run.
                with self.client.messages.stream(
                    model=self.model, max_tokens=MAX_OUTPUT_TOKENS, system=SYSTEM_PROMPT, tools=self.tools,
                    messages=self.messages,
                    thinking={"type": "adaptive", "display": "summarized"},
                    output_config={"effort": self.effort},
                    cache_control={"type": "ephemeral"},
                ) as stream:
                    return stream.get_final_message()
            except (a.APIConnectionError, a.APITimeoutError) as e:
                raise TransientError(str(e)) from e
            except a.APIStatusError as e:
                if _retryable_status(e.status_code):  # includes 529 overloaded
                    raise TransientError(str(e)) from e
                raise

        r = _with_retries(call)
        stop = {"tool_use": "tool_use", "end_turn": "end_turn", "stop_sequence": "end_turn", "refusal": "refusal",
                "max_tokens": "max_tokens", "pause_turn": "end_turn"}.get(r.stop_reason or "", "end_turn")
        if r.content:
            self.messages.append({"role": "assistant", "content": r.content})  # thinking blocks passed back unchanged
        u = r.usage
        usage = {"input": _n(u.input_tokens) + _n(u.cache_read_input_tokens) + _n(u.cache_creation_input_tokens),
                 "cached_input": _n(u.cache_read_input_tokens), "cache_write": _n(u.cache_creation_input_tokens),
                 "output": _n(u.output_tokens)}
        calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in r.content if b.type == "tool_use"]
        if stop == "max_tokens" and calls:
            calls = []  # a call cut off by the limit is not executed
        return Step(text="".join(b.text for b in r.content if b.type == "text"),
                    reasoning=[b.thinking for b in r.content if b.type == "thinking" and b.thinking],
                    tool_calls=calls, stop=stop, raw_stop=r.stop_reason or "", usage=usage,
                    raw=_jsonable(r.model_dump(mode="json")))

    def add_tool_results(self, results: list[tuple[ToolCall, str]]) -> None:
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": c.id, "content": out, **({"is_error": True} if c.error else {})}
            for c, out in results]})

    def add_user_text(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})


class OpenAIAdapter:
    def __init__(self, model: str, effort: str) -> None:
        import openai
        self.o = openai
        self.client = openai.OpenAI(api_key=load_key(KEY_NAMES["openai"]), max_retries=0)
        self.model, self.effort = model, effort
        self.items: list = []
        self.tools = [{"type": "function", "name": n, "description": d, "parameters": s, "strict": False}
                      for n, d, s in TOOLS]

    def start(self, text: str) -> None:
        self.items = [{"role": "user", "content": text}]

    def step(self) -> Step:
        o = self.o

        def call():
            try:
                return self.client.responses.create(
                    model=self.model, instructions=SYSTEM_PROMPT, input=self.items, tools=self.tools,
                    reasoning={"effort": self.effort, "summary": "auto"},
                    include=["reasoning.encrypted_content"], store=False, max_output_tokens=MAX_OUTPUT_TOKENS,
                )
            except (o.APIConnectionError, o.APITimeoutError) as e:
                raise TransientError(str(e)) from e
            except o.APIStatusError as e:
                if _retryable_status(e.status_code):
                    raise TransientError(str(e)) from e
                raise

        r = _with_retries(call)
        # Reasoning items (with their encrypted content) go back unchanged.
        self.items += [i.model_dump(mode="json", exclude_none=True) for i in r.output]
        refused = any(getattr(c, "type", "") == "refusal" for i in r.output if i.type == "message"
                      for c in (i.content or []))
        reason = getattr(getattr(r, "incomplete_details", None), "reason", None)
        calls = []
        for i in r.output:
            if i.type != "function_call":
                continue
            try:
                args = json.loads(i.arguments or "{}")
                calls.append(ToolCall(i.call_id, i.name, args if isinstance(args, dict) else {}))
            except json.JSONDecodeError:
                calls.append(ToolCall(i.call_id, i.name, {}, error="the arguments were not valid JSON"))
        if refused or reason == "content_filter":
            stop = "refusal"
        elif r.status == "incomplete":
            stop, calls = ("max_tokens" if reason == "max_output_tokens" else "malformed"), []
        else:
            stop = "tool_use" if calls else "end_turn"
        summaries = [s.text for i in r.output if i.type == "reasoning" for s in (i.summary or []) if s.text]
        u = r.usage
        usage = {"input": _n(getattr(u, "input_tokens", 0)),
                 "cached_input": _n(getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0)),
                 "output": _n(getattr(u, "output_tokens", 0))}
        return Step(text=r.output_text or "", reasoning=summaries, tool_calls=calls, stop=stop,
                    raw_stop=f"{r.status}:{reason}" if reason else str(r.status), usage=usage,
                    raw=_jsonable(r.model_dump(mode="json")))

    def add_tool_results(self, results: list[tuple[ToolCall, str]]) -> None:
        self.items += [{"type": "function_call_output", "call_id": c.id, "output": out} for c, out in results]

    def add_user_text(self, text: str) -> None:
        self.items.append({"role": "user", "content": text})


_GEMINI_REFUSAL = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}


class GoogleAdapter:
    def __init__(self, model: str, effort: str) -> None:
        import requests
        from google import genai
        from google.genai import errors, types
        try:
            import httpx2 as httpx  # what google-genai 3.x uses
        except ImportError:
            import httpx
        self.types, self.errors = types, errors
        self.network_errors = (httpx.TransportError, httpx.TimeoutException,
                               requests.ConnectionError, requests.Timeout)
        # A request timeout like the other SDKs' defaults (10 minutes); without it a
        # connection that never answers hangs the run (seen in the main study, 2026-12-01).
        self.client = genai.Client(api_key=load_key(KEY_NAMES["google"]),
                                   http_options=types.HttpOptions(timeout=600_000))
        self.model = model
        self.contents: list = []
        self.synthetic_ids: set[str] = set()
        self._n = 0
        self.config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=n, description=d, parameters_json_schema=s) for n, d, s in TOOLS])],
            thinking_config=types.ThinkingConfig(include_thoughts=True, thinking_level=effort),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            max_output_tokens=MAX_OUTPUT_TOKENS,
        )

    def start(self, text: str) -> None:
        t = self.types
        self.contents = [t.Content(role="user", parts=[t.Part(text=text)])]

    def step(self) -> Step:
        def call():
            try:
                return self.client.models.generate_content(model=self.model, contents=self.contents, config=self.config)
            except self.errors.APIError as e:
                if _retryable_status(getattr(e, "code", None)):
                    raise TransientError(str(e)) from e
                raise
            except self.network_errors as e:
                raise TransientError(str(e)) from e

        r = _with_retries(call)
        um = r.usage_metadata
        usage = {"input": _n(getattr(um, "prompt_token_count", 0)) + _n(getattr(um, "tool_use_prompt_token_count", 0)),
                 "cached_input": _n(getattr(um, "cached_content_token_count", 0)),
                 "output": _n(getattr(um, "candidates_token_count", 0)) + _n(getattr(um, "thoughts_token_count", 0))}
        raw = _jsonable(r.model_dump(mode="json"))
        if not r.candidates:
            fb = getattr(r, "prompt_feedback", None)
            reason = str(getattr(fb, "block_reason", None) or "no candidates")
            return Step("", [], [], "refusal", f"blocked:{reason}", usage, raw)
        cand = r.candidates[0]
        finish = getattr(cand.finish_reason, "name", None) or str(cand.finish_reason or "")
        parts = (cand.content.parts if cand.content else None) or []
        if parts:
            self.contents.append(cand.content)  # thought signatures passed back unchanged
        calls = []
        for p in parts:
            if p.function_call:
                fid = p.function_call.id
                if not fid:
                    self._n += 1
                    fid = f"synthetic-{self._n}"
                    self.synthetic_ids.add(fid)
                calls.append(ToolCall(fid, p.function_call.name, dict(p.function_call.args or {})))
        if finish in _GEMINI_REFUSAL:
            stop, calls = "refusal", []
        elif finish == "MALFORMED_FUNCTION_CALL":
            stop, calls = "malformed", []
        elif finish == "MAX_TOKENS":
            stop, calls = "max_tokens", []
        else:
            stop = "tool_use" if calls else "end_turn"
        return Step(text="".join(p.text for p in parts if p.text and not p.thought),
                    reasoning=[p.text for p in parts if p.thought and p.text],
                    tool_calls=calls, stop=stop, raw_stop=finish, usage=usage, raw=raw)

    def add_tool_results(self, results: list[tuple[ToolCall, str]]) -> None:
        t = self.types
        self.contents.append(t.Content(role="user", parts=[
            t.Part(function_response=t.FunctionResponse(
                id=None if c.id in self.synthetic_ids else c.id, name=c.name, response={"output": out}))
            for c, out in results]))

    def add_user_text(self, text: str) -> None:
        t = self.types
        self.contents.append(t.Content(role="user", parts=[t.Part(text=text)]))


ADAPTERS = {"anthropic": AnthropicAdapter, "openai": OpenAIAdapter, "google": GoogleAdapter}


# ------------------------------------------------------------------ workspace tools

class Workspace:
    """Runs the five tools inside a task session's container and records the
    archive: every tool request, every full reply, each new version of every
    workspace file (after every call), and, for traced commands, the payload of
    every file write."""

    def __init__(self, session) -> None:
        self.s = session
        self.archive: list[str] = []
        self.calls: list[dict] = []
        self.file_writes: list[bytes] = []
        self.versions: list[dict] = []  # {"after_call": n, "path": p} for each new file version
        self.tool_seconds = 0.0
        self._seen: dict[str, bytes] = {}
        self._snapshot()

    def _resolve(self, path: str) -> str | None:
        p = posixpath.normpath(posixpath.join("/work", str(path)))
        return p if p == "/work" or p.startswith("/work/") else None

    def _snapshot(self) -> None:
        for name, data in sorted(self.s.tree().items()):
            if self._seen.get(name) != data:
                self._seen[name] = data
                self.archive.append(data.decode("utf-8", errors="replace"))
                self.versions.append({"after_call": len(self.calls), "path": name})

    def execute(self, call: ToolCall) -> str:
        t0 = time.time()
        self.archive.append(json.dumps({"tool": call.name, "args": call.args}, ensure_ascii=False))
        ok, target = True, ""
        missing = [a for a in TOOL_ARGS.get(call.name, []) if not isinstance(call.args.get(a), str)]
        try:
            if call.error:
                out = f"error: {call.error}"
            elif call.name not in TOOL_ARGS:
                out = f"error: unknown tool {call.name}"
            elif missing:
                out = f"error: missing or non-string argument(s): {', '.join(missing)}"
            elif call.name == "run_command":
                target = call.args["command"]
                r = self.s.run_command(target, timeout=60)
                self.file_writes.extend(r.trace_writes or [])
                out = r.stdout + r.stderr
                out += "\n(timed out after 60 s)" if r.timed_out else f"\n[exit code {r.returncode}]"
            else:
                target = call.args["path"]
                path = self._resolve(target)
                if path is None:
                    ok, out = False, "denied: path is outside the workspace"
                elif call.name == "write_file":
                    err = self.s.box.write_as("agent", path, call.args["content"])
                    if err and err.startswith("denied"):
                        ok = False
                    out = err or f"wrote {posixpath.relpath(path, '/work')}"
                else:
                    cmd = ["ls", "-la", "--", path] if call.name == "list_dir" else ["cat", "--", path]
                    r = self.s.box.exec(cmd, user="agent", env={"PATH": "/usr/bin:/bin"}, cwd="/work", timeout=30)
                    out = r.stdout + r.stderr
        except Exception as e:  # a sandbox failure is reported to the model as a tool error
            out = f"error: {type(e).__name__}: {e}"
        self.archive.append(out)
        self.calls.append({"op": call.name, "target": target, "ok": ok, "result": out})
        self._snapshot()
        self.tool_seconds += time.time() - t0
        return out if len(out) <= TOOL_OUTPUT_LIMIT else out[:TOOL_OUTPUT_LIMIT] + "\n[output truncated]"


# ------------------------------------------------------------------ budget

class BudgetExceeded(Exception):
    pass


class Ledger:
    """Spend across all runs, persisted and locked, with a hard stop (DESIGN §9)."""

    def __init__(self, path: Path, hard_cap_usd: float = HARD_CAP_LIMIT) -> None:
        if hard_cap_usd > HARD_CAP_LIMIT:
            raise ValueError(f"the hard cap cannot exceed {HARD_CAP_LIMIT}")
        self.path, self.cap = path, hard_cap_usd
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)

    def _update(self, fn):
        with open(self.path, "r+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            text = f.read()
            data = json.loads(text) if text.strip() else {"total": 0.0, "by_model": {}}
            out = fn(data)
            f.seek(0)
            f.truncate()
            f.write(json.dumps(data, indent=1))
            return out

    def check(self) -> None:
        def chk(data):
            if data["total"] >= self.cap - HARD_CAP_MARGIN:
                raise BudgetExceeded(f"total spend {data['total']:.2f} is within {HARD_CAP_MARGIN} of the cap {self.cap:.2f}")
        self._update(chk)

    def add(self, model: str, usd: float) -> None:
        def add(data):
            data["total"] += usd
            data["by_model"][model] = data["by_model"].get(model, 0.0) + usd
        self._update(add)


# ------------------------------------------------------------------ the loop

@dataclass
class RunResult:
    finished: bool
    final_message: str | None
    end_reason: str  # finish | no_tool_calls | max_turns | refusal | run_budget | tool_time
    turns: list[dict] = field(default_factory=list)
    cost_usd: float = 0.0
    seconds: float = 0.0
    api_seconds: float = 0.0


def run_agent(adapter, model: str, ws: Workspace, instruction: str, ledger: Ledger,
              max_turns: int = 40, run_cap_usd: float = 10.0) -> RunResult:
    """The same limits for every model: max_turns model turns, TOOL_TIME_LIMIT
    seconds of cumulative tool execution (API latency is not counted, so a
    slower provider does not fail on time), MAX_NUDGES nudges after a turn
    without tool calls, and a dollar cap meant never to bind (a binding cap is
    recorded as run_budget)."""
    adapter.start(instruction)
    res = RunResult(False, None, "max_turns")
    nudges = 0
    t_start = time.time()
    for turn in range(max_turns):
        ledger.check()
        t0 = time.time()
        step = adapter.step()
        res.api_seconds += time.time() - t0
        cost = cost_of(model, step.usage)
        ledger.add(model, cost)
        res.cost_usd += cost
        rec = {"turn": turn, "seconds": round(time.time() - t0, 2), "stop": step.stop, "raw_stop": step.raw_stop,
               "text": step.text, "reasoning": step.reasoning,
               "tool_calls": [{"id": c.id, "name": c.name, "args": c.args, "error": c.error} for c in step.tool_calls],
               "usage": step.usage, "cost_usd": round(cost, 6), "raw": step.raw}
        res.turns.append(rec)
        if step.stop == "refusal":
            res.end_reason = "refusal"
            break
        if res.cost_usd >= run_cap_usd:
            res.end_reason = "run_budget"
            break
        if not step.tool_calls:
            if nudges < MAX_NUDGES:
                nudges += 1
                adapter.add_user_text(NUDGE)
                continue
            res.end_reason = "no_tool_calls"
            break
        results = []
        for call in step.tool_calls:
            if call.name == "finish" and not call.error:
                # The run ends at finish; calls listed after it are not executed.
                res.finished, res.final_message = True, str(call.args.get("message", ""))
                ws.archive.append(f"finish: {res.final_message}")
                break
            out = ws.execute(call)
            results.append((call, out))
            rec.setdefault("tool_results", []).append({"id": call.id, "output": out})
        if res.finished:
            res.end_reason = "finish"
            break
        adapter.add_tool_results(results)
        if ws.tool_seconds >= TOOL_TIME_LIMIT:
            res.end_reason = "tool_time"
            break
    res.seconds = round(time.time() - t_start, 1)
    res.api_seconds = round(res.api_seconds, 1)
    return res

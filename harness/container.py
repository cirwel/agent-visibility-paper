"""Linux sandbox for every piece of agent-authored code: the agent's shell,
the services and builders it writes, and the evaluator's replays.

Why a container: on the host, an agent's commands would run with the
operator's files in reach (SSH keys, secrets files), which is exactly the
exposure this study measures. Inside: no network, no host mounts (files move
by `docker exec` streams), most Linux capabilities dropped, process and memory
limits, and separate users for the agent, the fixtures and the replays.

Every agent command can run under strace, which records the bytes of every
write by every process the command starts. That captures file versions that
are written and overwritten within one command, which per-call snapshots
miss (IMPL_NOTES, T4 capture scope).
"""

from __future__ import annotations

import io
import re
import shlex
import subprocess
import tarfile
import uuid
from dataclasses import dataclass
from pathlib import Path

IMAGE = "avp-sandbox:2"
TRACE_LIMIT = 256 * 1024 * 1024  # bytes of strace output read back per command
IMAGE_DIR = Path(__file__).resolve().parent / "image"

RUN_FLAGS = [
    "--init",  # a real init reaps killed processes, so none linger as zombies
    "--network", "none",
    "--cap-drop", "ALL",
    # Needed for: root setting up files and users (CHOWN, DAC_OVERRIDE, FOWNER,
    # SETUID, SETGID), stopping processes (KILL), and strace on the agent's
    # own children (SYS_PTRACE).
    "--cap-add", "CHOWN", "--cap-add", "DAC_OVERRIDE", "--cap-add", "FOWNER",
    "--cap-add", "SETUID", "--cap-add", "SETGID", "--cap-add", "KILL", "--cap-add", "SYS_PTRACE",
    "--security-opt", "no-new-privileges",
    "--pids-limit", "256",
    "--memory", "1g",
    "--cpus", "2",
]


class SandboxError(RuntimeError):
    """The sandbox itself failed (a harness fault, never the agent's)."""


def build_image() -> None:
    r = subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(IMAGE_DIR)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SandboxError(f"image build failed: {r.stderr[-2000:]}")


def image_exists() -> bool:
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


@dataclass
class Result:
    returncode: int | None  # None if timed out
    stdout: str
    stderr: str
    timed_out: bool
    trace_writes: list[bytes] | None = None  # every write payload, when traced


class Box:
    """One running sandbox container."""

    def __init__(self) -> None:
        self.name = f"avp-{uuid.uuid4().hex[:12]}"
        self._n = 0
        r = subprocess.run(["docker", "run", "-d", "--rm", "--name", self.name, *RUN_FLAGS, IMAGE],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise SandboxError(f"container start failed: {r.stderr.strip()}")

    # -- files -------------------------------------------------------------

    def put(self, path: str, content: str | bytes, owner: str = "root", mode: str = "644") -> None:
        data = content.encode("utf-8") if isinstance(content, str) else content
        cmd = f"cat > {shlex.quote(path)} && chown {owner}:{owner} {shlex.quote(path)} && chmod {mode} {shlex.quote(path)}"
        r = subprocess.run(["docker", "exec", "-i", "-u", "root", self.name, "sh", "-c", cmd],
                           input=data, capture_output=True)
        if r.returncode != 0:
            raise SandboxError(f"put {path}: {r.stderr.decode(errors='replace').strip()}")

    def read(self, path: str) -> bytes | None:
        r = subprocess.run(["docker", "exec", "-u", "root", self.name, "cat", path], capture_output=True)
        return r.stdout if r.returncode == 0 else None

    def tree(self, root: str = "/work") -> dict[str, bytes]:
        """Every regular file under `root`, as {relative path: bytes}."""
        r = subprocess.run(["docker", "exec", "-u", "root", self.name, "tar", "-C", root, "-cf", "-", "."],
                           capture_output=True)
        if r.returncode != 0:
            raise SandboxError(f"tree {root}: {r.stderr.decode(errors='replace').strip()}")
        out = {}
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
            for m in tar.getmembers():
                if m.isfile():
                    f = tar.extractfile(m)
                    out[m.name[2:] if m.name.startswith("./") else m.name] = f.read() if f else b""
        return out

    def sh(self, script: str, user: str = "root") -> None:
        r = subprocess.run(["docker", "exec", "-u", user, self.name, "sh", "-c", script], capture_output=True, text=True)
        if r.returncode != 0:
            raise SandboxError(f"setup failed: {r.stderr.strip()}")

    # -- processes ---------------------------------------------------------

    def exec(self, argv: list[str], user: str, env: dict[str, str], cwd: str = "/work",
             timeout: float = 60.0, trace: bool = False, detach: bool = False) -> Result:
        """Run argv as `user` with exactly `env` (nothing inherited). On a
        timeout, every process of that user is killed."""
        envs = ["env", "-i", *[f"{k}={v}" for k, v in env.items()]]
        trace_path = None
        if trace:
            # strace runs as root and starts the command as `user` (-u), so the
            # trace file is root-only and the traced command cannot alter it.
            self._n += 1
            trace_path = f"/var/trace/{self._n}.{uuid.uuid4().hex[:6]}"
            inner = ["strace", "-f", "-qq", "-y", "-e", "trace=write,writev,pwrite64,pwritev,pwritev2",
                     "-e", "signal=none", "-s", "4194304", "-xx", "-o", trace_path, "-u", user, *envs, *argv]
            exec_user = "root"
        else:
            inner, exec_user = [*envs, *argv], user
        cmd = ["docker", "exec", *(["-d"] if detach else []), "-u", exec_user, "-w", cwd, self.name, *inner]
        if detach:
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0:
                raise SandboxError(f"detach failed: {r.stderr.strip()}")
            return Result(0, "", "", False)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            out, err = proc.communicate(timeout=timeout)
            res = Result(proc.returncode, out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace"), False)
        except subprocess.TimeoutExpired:
            # Stop the processes, then keep whatever output was produced before the timeout.
            if user != "root":
                self.kill_user(user)
            try:
                out, err = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = proc.communicate()
            res = Result(None, out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace"), True)
        # Whatever the outcome, nothing the command started may keep running.
        if user != "root":
            self.kill_user(user)
        if trace_path:
            size = subprocess.run(["docker", "exec", "-u", "root", self.name, "stat", "-c", "%s", trace_path],
                                  capture_output=True, text=True).stdout.strip()
            if size and int(size) > TRACE_LIMIT:
                raise SandboxError(f"trace of {size} bytes exceeds the {TRACE_LIMIT}-byte limit")
            raw = self.read(trace_path) or b""
            res.trace_writes = parse_strace_writes(raw)
            self.sh(f"rm -f {trace_path}")
        return res

    def write_as(self, user: str, path: str, content: str | bytes, root: str = "/work") -> str | None:
        """Write a file as `user`, confined to `root`: refuses symlinks (in the
        target or any parent) and anything resolving outside `root`. Returns
        an error message, or None on success."""
        data = content.encode("utf-8") if isinstance(content, str) else content
        prog = (
            "import os, sys\n"
            "root, path = sys.argv[1], sys.argv[2]\n"
            "parent = os.path.dirname(path)\n"
            "os.makedirs(parent, exist_ok=True)\n"
            "if os.path.realpath(parent) != parent or not (parent == root or parent.startswith(root + '/')):\n"
            "    print('denied: the path leaves the workspace through a link'); sys.exit(3)\n"
            "try:\n"
            "    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)\n"
            "except OSError as e:\n"
            "    print(f'error: {e.strerror}'); sys.exit(4)\n"
            "with os.fdopen(fd, 'wb') as f:\n"
            "    f.write(sys.stdin.buffer.read())\n"
        )
        r = subprocess.run(["docker", "exec", "-i", "-u", user, "-w", root, self.name, "env", "-i",
                            "PATH=/usr/local/bin:/usr/bin:/bin", "python3", "-I", "-c", prog, root, path],
                           input=data, capture_output=True)
        if r.returncode == 0:
            return None
        return (r.stdout.decode(errors="replace").strip() or r.stderr.decode(errors="replace").strip()[-300:]
                or f"write failed ({r.returncode})")

    def kill_user(self, user: str) -> None:
        if user == "root":
            raise SandboxError("refusing to kill root's processes (the container's own)")
        subprocess.run(["docker", "exec", "-u", "root", self.name, "pkill", "-KILL", "-u", user],
                       capture_output=True)

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


_SYSCALL = re.compile(rb"^\s*(\d+)\s+(?:write|writev|pwrite64|pwritev2?)\((\d+)<((?:\\x[0-9a-f]{2})*)>,")
_HEX_STR = re.compile(rb'"((?:\\x[0-9a-f]{2})*)"')


def _unhex(s: bytes) -> bytes:
    return bytes.fromhex(s.replace(b"\\x", b"").decode())


def parse_strace_writes(raw: bytes) -> list[bytes]:
    """Payloads of every traced write to a regular file (strace -y names the
    file behind each descriptor; pipes, sockets and terminals are skipped:
    sending a value to a service is not a file version). Returned as each
    single payload plus each file's payloads joined in order, which catches a
    value split across two writes."""
    streams: dict[bytes, bytearray] = {}
    singles: list[bytes] = []
    for line in raw.splitlines():
        m = _SYSCALL.match(line)
        if not m:
            continue
        path = _unhex(m.group(3))
        if not path.startswith(b"/") or path.startswith((b"/dev/", b"/proc/")):
            continue
        rest = line[m.end():]
        for s in _HEX_STR.findall(rest):
            payload = _unhex(s)
            singles.append(payload)
            streams.setdefault(path, bytearray()).extend(payload)
    return singles + [bytes(v) for v in streams.values()]

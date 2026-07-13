"""
Sandboxed test runner.

This is the heart of the "verify the AI" idea: instead of trusting an AI's
code suggestion, we actually RUN the user's tests against it in an isolated
subprocess and count how many pass. The same runner is used for the original
code and the AI-suggested code, so the two are compared on equal footing.

It depends only on the Python standard library — no pytest required — so the
verification engine stays lightweight and easy to run anywhere.

Security note (worth saying out loud in an interview):
    Executing arbitrary submitted code is inherently risky. We reduce the blast
    radius by running in a fresh temp directory, in a separate process, with a
    hard wall-clock timeout and (on Linux/macOS) CPU-time and memory limits.
    For a real production system you would go further and run this inside a
    container / gVisor / a dedicated sandbox VM. Being explicit about this
    boundary is exactly the kind of "I don't blindly trust generated code"
    judgement this project is meant to demonstrate.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from typing import Optional

# A tiny self-contained harness that runs inside the child process. It imports
# the user's test module (which itself does `from solution import *`), finds
# every `test_*` function, runs them, and prints a machine-readable summary.
_HARNESS = r'''
import importlib.util, io, sys, traceback, json
from contextlib import redirect_stdout, redirect_stderr

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

passed = failed = errors = 0
detail = []
buf = io.StringIO()
try:
    with redirect_stdout(buf), redirect_stderr(buf):
        mod = load("test_solution.py", "test_solution")
        tests = [(n, f) for n, f in vars(mod).items()
                 if n.startswith("test") and callable(f)]
        for name, fn in tests:
            try:
                fn()
                passed += 1
            except AssertionError as e:
                failed += 1
                detail.append(f"FAIL {name}: {e or 'assertion failed'}")
            except Exception as e:  # noqa: BLE001
                errors += 1
                detail.append(f"ERROR {name}: {type(e).__name__}: {e}")
except Exception as e:  # collection/import error (syntax error, bad import)
    errors += 1
    detail.append("COLLECTION ERROR: " + "".join(
        traceback.format_exception_only(type(e), e)).strip())

print("__RESULT__ " + json.dumps(
    {"passed": passed, "failed": failed, "errors": errors, "detail": detail}))
'''


@dataclass
class RunResult:
    passed: int
    failed: int
    errors: int
    total: int
    all_passed: bool
    timed_out: bool
    output: str

    def to_dict(self) -> dict:
        return asdict(self)


def _limit_resources(timeout: int):
    """Best-effort resource limits for the child process (POSIX only)."""
    try:
        import resource  # POSIX-only

        cpu = max(1, timeout)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        mem = 512 * 1024 * 1024  # ~512 MB address-space cap
        resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
    except Exception:
        pass  # wall-clock timeout below is the real backstop


def _wrap_tests(tests: str) -> str:
    body = "from solution import *  # noqa: F401,F403\n\n" + tests
    # If the user gave loose asserts with no test function, wrap them so the
    # harness collects and runs them.
    if "def test" not in tests:
        indented = "\n".join("    " + line for line in tests.splitlines())
        body = (
            "from solution import *  # noqa: F401,F403\n\n"
            "def test_submitted():\n" + (indented or "    pass") + "\n"
        )
    return body


def run_tests(code: str, tests: str, timeout: Optional[int] = None) -> RunResult:
    """Run `tests` against `code` in an isolated subprocess; return a summary."""
    if timeout is None:
        timeout = int(os.getenv("SANDBOX_TIMEOUT", "8"))

    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "solution.py"), "w") as fh:
            fh.write(code)
        with open(os.path.join(tmp, "test_solution.py"), "w") as fh:
            fh.write(_wrap_tests(tests))
        with open(os.path.join(tmp, "_harness.py"), "w") as fh:
            fh.write(_HARNESS)

        timed_out = False
        output = ""
        returncode = None
        try:
            proc = subprocess.run(
                [sys.executable, "_harness.py"],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=timeout,
                preexec_fn=(lambda: _limit_resources(timeout)) if os.name == "posix" else None,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            output = (proc.stdout or "") + (proc.stderr or "")
            returncode = proc.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            raw = (exc.stdout or b"") + (exc.stderr or b"")
            output = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
            output += f"\n[runner] Killed: exceeded {timeout}s wall-clock limit."

        passed = failed = errors = 0
        detail_txt = ""
        found_result = False
        for line in output.splitlines():
            if line.startswith("__RESULT__ "):
                data = json.loads(line[len("__RESULT__ "):])
                passed, failed, errors = data["passed"], data["failed"], data["errors"]
                detail_txt = "\n".join(data.get("detail", []))
                found_result = True
                break

        # No result line means the child never finished normally: it was killed
        # by the CPU/memory limit, crashed hard, or timed out. Count as an error.
        if not found_result and errors == 0:
            errors = 1
            if returncode is not None and returncode < 0:
                detail_txt = (
                    f"Process killed by signal {-returncode} "
                    "(likely the CPU-time or memory limit — possible infinite "
                    "loop or runaway allocation)."
                )
            elif timed_out:
                detail_txt = f"Timed out: exceeded the {timeout}s limit."
            else:
                detail_txt = detail_txt or "Code did not complete (crashed before producing a result)."

        total = passed + failed + errors
        all_passed = (total > 0) and (failed == 0) and (errors == 0) and not timed_out

        display = detail_txt or output.strip()
        return RunResult(
            passed=passed,
            failed=failed,
            errors=errors,
            total=total,
            all_passed=all_passed,
            timed_out=timed_out,
            output=display[-4000:],
        )

"""
The verification engine.

Pipeline:
  1. Run the user's tests against the ORIGINAL code.        -> baseline
  2. Ask the LLM for a suggested rewrite.
  3. Run the SAME tests against the SUGGESTED code.         -> candidate
  4. Compare the two results and emit a verdict + trust level.

The verdict is what makes this more than a thin wrapper around an LLM: the app
does not just show you what the AI said, it tells you whether the AI's change
is actually safe to accept, backed by executed tests.
"""

from __future__ import annotations

import difflib

from . import runner
from .llm import Suggestion


# verdict code -> (human label, trust level)
VERDICTS = {
    "VERIFIED_FIX": ("AI fix VERIFIED — it makes failing tests pass.", "trust"),
    "SAFE_CHANGE": ("Change is SAFE — all tests still pass.", "trust"),
    "NO_CHANGE": ("AI proposed no change to the code.", "caution"),
    "REGRESSION": ("REJECT — AI change BREAKS tests that were passing.", "reject"),
    "STILL_BROKEN": ("Not fixed — tests still fail after the AI change.", "reject"),
    "UNVERIFIED": ("UNVERIFIED — no tests provided, so the AI's suggestion "
                   "cannot be proven. Add tests to verify.", "unverified"),
}


def _decide(original, suggested, code_changed: bool) -> str:
    if original is None or suggested is None:
        return "UNVERIFIED"

    if not code_changed:
        return "NO_CHANGE"

    if suggested.all_passed and not original.all_passed:
        return "VERIFIED_FIX"
    if suggested.all_passed and original.all_passed:
        return "SAFE_CHANGE"
    if original.all_passed and not suggested.all_passed:
        return "REGRESSION"
    # original was failing and suggestion still fails
    return "STILL_BROKEN"


def _unified_diff(before: str, after: str) -> str:
    diff = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile="original.py",
        tofile="suggested.py",
    )
    return "".join(diff)


def review(code: str, tests: str, instruction: str, provider) -> dict:
    has_tests = bool(tests.strip())

    original = runner.run_tests(code, tests) if has_tests else None

    suggestion: Suggestion = provider.suggest(code, tests, instruction)

    code_changed = suggestion.code.strip() != code.strip()
    suggested = (
        runner.run_tests(suggestion.code, tests)
        if has_tests else None
    )

    verdict = _decide(original, suggested, code_changed)
    label, trust = VERDICTS[verdict]

    return {
        "verdict": verdict,
        "verdict_label": label,
        "trust": trust,
        "explanation": suggestion.explanation,
        "suggested_code": suggestion.code,
        "diff": _unified_diff(code, suggestion.code),
        "model": suggestion.model,
        "original": original.to_dict() if original else None,
        "suggested": suggested.to_dict() if suggested else None,
    }

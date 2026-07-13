"""
Tests for the verification engine.

We use a StubProvider so we can control exactly what "the AI" returns and assert
that the verdict logic reacts correctly. This is the part an interviewer will
care about: the app's value is the verdict, so the verdict is what we test.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import verifier
from app.llm import Suggestion


class StubProvider:
    model = "stub"

    def __init__(self, code):
        self._code = code

    def suggest(self, code, tests, instruction):
        return Suggestion(code=self._code, explanation="stub", model=self.model)


BUGGY = (
    "def average(numbers):\n"
    "    total = 0\n"
    "    for n in numbers:\n"
    "        total += n\n"
    "    return total / len(numbers)\n"
)

FIXED = (
    "def average(numbers):\n"
    "    if not numbers:\n"
    "        return 0\n"
    "    return sum(numbers) / len(numbers)\n"
)

TESTS = (
    "def test_basic():\n"
    "    assert average([2, 4, 6]) == 4\n\n"
    "def test_empty():\n"
    "    assert average([]) == 0\n"
)


def test_verified_fix():
    """Buggy original, correct suggestion -> VERIFIED_FIX / trust."""
    result = verifier.review(BUGGY, TESTS, "fix it", StubProvider(FIXED))
    assert result["verdict"] == "VERIFIED_FIX"
    assert result["trust"] == "trust"
    assert result["original"]["all_passed"] is False
    assert result["suggested"]["all_passed"] is True


def test_regression_is_rejected():
    """Working original, suggestion that breaks a test -> REGRESSION / reject."""
    good = (
        "def average(numbers):\n"
        "    if not numbers:\n"
        "        return 0\n"
        "    return sum(numbers) / len(numbers)\n"
    )
    breaks = (
        "def average(numbers):\n"
        "    return sum(numbers) / len(numbers)\n"  # reintroduces empty-list bug
    )
    result = verifier.review(good, TESTS, "improve", StubProvider(breaks))
    assert result["verdict"] == "REGRESSION"
    assert result["trust"] == "reject"


def test_safe_change_when_both_pass():
    good = FIXED
    equivalent = (
        "def average(numbers):\n"
        "    return sum(numbers) / len(numbers) if numbers else 0\n"
    )
    result = verifier.review(good, TESTS, "tidy up", StubProvider(equivalent))
    assert result["verdict"] == "SAFE_CHANGE"
    assert result["trust"] == "trust"


def test_no_change_detected():
    result = verifier.review(FIXED, TESTS, "improve", StubProvider(FIXED))
    assert result["verdict"] == "NO_CHANGE"


def test_unverified_without_tests():
    result = verifier.review(BUGGY, "", "fix it", StubProvider(FIXED))
    assert result["verdict"] == "UNVERIFIED"
    assert result["trust"] == "unverified"


def test_still_broken():
    """Buggy original, still-buggy suggestion -> STILL_BROKEN."""
    still_bad = (
        "def average(numbers):\n"
        "    return sum(numbers) / len(numbers)  # still no empty guard\n"
    )
    result = verifier.review(BUGGY, TESTS, "fix it", StubProvider(still_bad))
    assert result["verdict"] == "STILL_BROKEN"
    assert result["trust"] == "reject"

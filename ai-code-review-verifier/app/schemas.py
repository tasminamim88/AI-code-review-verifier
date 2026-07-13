"""Pydantic request/response models for the REST API."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ReviewRequest(BaseModel):
    code: str = Field(..., description="The Python code/function to review.")
    tests: str = Field(
        "",
        description=(
            "pytest-style tests (def test_...(): with asserts) OR loose "
            "asserts. Used to VERIFY both the original and AI-suggested code."
        ),
    )
    instruction: str = Field(
        "Improve correctness, readability and efficiency. Fix any bugs.",
        description="What you want the AI to focus on.",
    )


class RunSummary(BaseModel):
    passed: int
    failed: int
    errors: int
    total: int
    all_passed: bool
    timed_out: bool
    output: str


class ReviewResponse(BaseModel):
    verdict: str                 # machine-readable code, e.g. VERIFIED_FIX
    verdict_label: str           # human-friendly one-liner
    trust: str                   # "trust" | "caution" | "reject" | "unverified"
    explanation: str             # the AI's rationale
    suggested_code: str
    diff: str
    model: str
    original: Optional[RunSummary] = None
    suggested: Optional[RunSummary] = None

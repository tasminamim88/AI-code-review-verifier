"""FastAPI application exposing the AI Code Review + Verification API."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .llm import get_provider
from .schemas import ReviewRequest, ReviewResponse
from . import verifier

load_dotenv()

app = FastAPI(
    title="AI Code Review Verifier",
    description=(
        "Suggests code improvements with an LLM, then VERIFIES them by running "
        "your tests against both the original and the suggested code."
    ),
    version="1.0.0",
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@app.get("/health")
def health() -> dict:
    provider = get_provider()
    return {
        "status": "ok",
        "mode": "mock (no API key)" if provider.model == "mock-offline" else "live",
        "model": provider.model,
    }


@app.post("/review", response_model=ReviewResponse)
def review(req: ReviewRequest) -> ReviewResponse:
    provider = get_provider()
    result = verifier.review(
        code=req.code,
        tests=req.tests,
        instruction=req.instruction,
        provider=provider,
    )
    return ReviewResponse(**result)


# Serve the single-page frontend at "/".
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(str(STATIC_DIR / "index.html"))

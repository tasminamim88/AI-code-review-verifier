"""
LLM provider abstraction.

Two providers:
  * OpenAIProvider  - calls any OpenAI-compatible chat endpoint (OpenAI, or
                      Gemini/Groq/OpenRouter via their compatible URLs).
  * MockProvider    - no network, no key. Returns the code unchanged with a
                      note. This exists so the app (and its verification
                      engine) is fully runnable and demoable WITHOUT an API key.

`get_provider()` picks the real one if LLM_API_KEY is set, else the mock.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass
class Suggestion:
    code: str
    explanation: str
    model: str


_CODE_FENCE = re.compile(r"```(?:python)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_code(text: str, fallback: str) -> str:
    """Pull the last python code fence out of an LLM reply."""
    matches = _CODE_FENCE.findall(text)
    if matches:
        return matches[-1].strip()
    return fallback


SYSTEM_PROMPT = (
    "You are a meticulous senior software engineer doing a code review. "
    "You are given a Python snippet and an instruction. Return a brief, "
    "specific explanation of the problems you found and the changes you made, "
    "then the FULL corrected code inside a single ```python code fence. "
    "Only return runnable code in the fence — no ellipses, no placeholders."
)


class OpenAIProvider:
    def __init__(self, api_key: str, base_url: str, model: str):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def suggest(self, code: str, tests: str, instruction: str) -> Suggestion:
        import httpx

        user = (
            f"Instruction: {instruction}\n\n"
            f"Code to review:\n```python\n{code}\n```\n"
        )
        if tests.strip():
            user += (
                f"\nThese tests must pass (do not change them):\n"
                f"```python\n{tests}\n```\n"
            )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}

        with httpx.Client(timeout=60) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"]
        suggested = _extract_code(content, fallback=code)
        # Strip the fenced code out of the explanation for a clean display.
        explanation = _CODE_FENCE.sub("", content).strip() or "(no explanation returned)"
        return Suggestion(code=suggested, explanation=explanation, model=self.model)


class MockProvider:
    """Offline stand-in. Does not modify the code; clearly labels itself."""

    model = "mock-offline"

    def suggest(self, code: str, tests: str, instruction: str) -> Suggestion:
        explanation = (
            "MOCK MODE — no LLM_API_KEY is set, so no real AI suggestion was "
            "generated. The verification engine still runs your tests against "
            "the (unchanged) code so you can see the pipeline work. Add an API "
            "key in .env to get real suggestions."
        )
        return Suggestion(code=code, explanation=explanation, model=self.model)


def get_provider():
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return MockProvider()
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    return OpenAIProvider(api_key=api_key, base_url=base_url, model=model)

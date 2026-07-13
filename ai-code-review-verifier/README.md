# AI Code Review Verifier

An AI code-review assistant that **doesn't blindly trust the AI**. You paste a
Python function and some tests; the app asks an LLM to suggest a fix, then
**runs your tests against both the original and the AI-suggested code** and gives
you a verdict on whether the change is actually safe to accept.

The interesting part isn't calling an LLM — anyone can do that. The interesting
part is the **verification layer** that executes the suggestion and proves
whether it works, so you get a trust signal instead of a leap of faith.

![verdict flow](docs/screenshot.png)

## Why this project exists

Modern engineering increasingly means working *with* AI coding assistants while
staying responsible for correctness. This project is a small, concrete
demonstration of exactly that discipline: use the model to move fast, then
verify its output with executed tests before you trust it.

## How it works

```
          ┌── run your tests ──▶  ORIGINAL result  ─┐
your code │                                          ├─▶  compare  ─▶  VERDICT
+ tests   │   LLM suggests a fix                     │                (+ trust level)
          └── run same tests ──▶  SUGGESTED result ─┘
```

The verdict is one of:

| Verdict          | Meaning                                              | Trust      |
|------------------|------------------------------------------------------|------------|
| `VERIFIED_FIX`   | Tests were failing; the AI's change makes them pass  | ✅ trust    |
| `SAFE_CHANGE`    | Tests passed before and still pass                   | ✅ trust    |
| `REGRESSION`     | Tests passed before but the AI's change breaks them  | ⛔ reject   |
| `STILL_BROKEN`   | Tests still fail after the change                    | ⛔ reject   |
| `NO_CHANGE`      | The AI proposed no change                            | ⚠️ caution |
| `UNVERIFIED`     | No tests provided — the suggestion can't be proven   | ❔ unverified |

## Architecture

```
app/
  main.py       FastAPI app + REST routes (/review, /health)
  schemas.py    Pydantic request/response models
  llm.py        Provider abstraction: OpenAI-compatible OR offline mock
  runner.py     Sandboxed, stdlib-only test runner (subprocess + timeout + limits)
  verifier.py   Orchestration + verdict logic  ← the core value
static/
  index.html    Single-page UI (no build step, no framework)
tests/
  test_verifier.py   Unit tests for the verdict logic
```

- **REST API** built with **FastAPI** — `POST /review` is the main endpoint.
- **The verification core (`runner.py` + `verifier.py`) uses only the Python
  standard library**, so it's easy to run and reason about.
- **Runs without an API key**: if `LLM_API_KEY` is unset, an offline *mock*
  provider is used so the whole pipeline (including verification) is demoable.

## Running it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # optional: add your API key for real suggestions
./run.sh                      # or: uvicorn app.main:app --reload
# open http://127.0.0.1:8000
```

### Using a real model (optional)

Put a key in `.env`. It works with any OpenAI-compatible endpoint:

```env
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
```

Without a key the app still runs in **mock mode** — the AI won't rewrite your
code, but you can see the test-runner and verdict engine work end to end.

## API example

```bash
curl -X POST http://127.0.0.1:8000/review \
  -H "Content-Type: application/json" \
  -d '{
    "code": "def average(n):\n    return sum(n)/len(n)",
    "tests": "def test_empty():\n    assert average([]) == 0",
    "instruction": "Fix the crash on an empty list."
  }'
```

## Running the tests

```bash
pip install pytest
pytest -q
```

The suite feeds a controlled "AI" (a stub) to the verifier and asserts every
verdict transition — verified fix, regression, safe change, still-broken,
no-change, and unverified.

## Security note

Executing submitted code is inherently risky. This project reduces the blast
radius with a fresh temp directory, a separate process, a wall-clock timeout,
and CPU/memory `rlimit`s on POSIX. A production system would go further
(containers / gVisor / a sandbox VM). The point of the project is exactly this
kind of *don't trust code you didn't verify* judgement.

## Roadmap ideas

- Let the AI also generate tests when the user provides none.
- Show line-coverage of the tests.
- Support more languages via pluggable runners.
- Persist review history in a database.

---

### One-line description for a CV / portfolio

> Built an AI code-review tool (Python, FastAPI) that suggests fixes with an LLM
> and then **verifies** them by executing the user's tests against both the
> original and suggested code in a sandboxed runner, returning a trust verdict —
> demonstrating responsible, verification-first use of AI coding assistants.

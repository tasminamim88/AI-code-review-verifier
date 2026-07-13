#!/usr/bin/env bash
# Start the app. Open http://127.0.0.1:8000 in your browser.
set -e
python -m uvicorn app.main:app --reload --port 8000

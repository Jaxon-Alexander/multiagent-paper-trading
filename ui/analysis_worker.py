"""Isolated analysis worker used by Streamlit to allow real cancellation.

Only reads a JSON request, calls the existing orchestrator, and writes a result
JSON file. The parent Streamlit process can terminate this process on Stop or
Clear/Cancel; no paper-order execution methods are imported here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

from runner import run_analysis


def _safe_error(exc: Exception) -> str:
    """Never echo values of known secrets to a browser error message."""
    message = str(exc)
    for name in ("GEMINI_API_KEY", "ALPACA_PAPER_API_KEY", "ALPACA_PAPER_SECRET_KEY", "LLM_API_KEY"):
        secret = os.getenv(name)
        if secret:
            message = message.replace(secret, "[REDACTED]")
    return f"{type(exc).__name__}: {message[:350]}"


def execute(request_path: Path, response_path: Path, progress_path: Path) -> int:
    def on_event(event: dict) -> None:
        # Progress contains only stage metadata, never freeform prompts or account data.
        progress = {key: event.get(key) for key in ("step", "event", "symbol", "ticker", "agent", "attempt", "max_attempts") if event.get(key) is not None}
        tmp = progress_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(progress), encoding="utf-8")
        tmp.replace(progress_path)

    try:
        args = json.loads(request_path.read_text(encoding="utf-8"))
        if set(args) != {"symbols", "live", "days", "prompt", "start_date", "end_date"}:
            raise ValueError("Unexpected UI request fields")
        result = run_analysis(**args, progress=on_event)
        response = {"ok": True, "result": result}
        exit_code = 0
    except Exception as exc:
        response = {"ok": False, "error": _safe_error(exc)}
        exit_code = 1
    response_path.write_text(json.dumps(response, default=str), encoding="utf-8")
    return exit_code


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: analysis_worker.py request.json result.json progress.json")
    raise SystemExit(execute(*[Path(arg) for arg in sys.argv[1:]]))

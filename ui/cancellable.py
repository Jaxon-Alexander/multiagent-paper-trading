"""Run an analysis in a killable child process rather than blocking Streamlit.

The app script checks Streamlit for stop/rerun requests every 0.3 seconds via
an st.* call; its finally block terminates the child if the user cancels.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
WORKER = Path(__file__).with_name("analysis_worker.py")

STAGE_LABELS = {
    "request": "Validating request",
    "paper_broker_request": "Contacting Alpaca paper account",
    "paper_broker_snapshot": "Reading paper portfolio",
    "paper_broker_error": "Paper portfolio unavailable; continuing",
    "start_symbol": "Starting ticker analysis",
    "agent_request": "Waiting for Gemini agent response",
    "agent_response": "Processing agent reasoning",
    "gemini_retry": "Gemini is busy; retrying this model request",
    "historical_data_request": "Contacting Alpaca market data",
    "historical_data": "Retrieving historical bars",
    "deterministic_calculation": "Calculating indicators in Python",
    "position_lookup": "Checking existing position",
    "news_sentiment_request": "Retrieving and analyzing live news (may require several model requests)",
    "news_sentiment": "Reviewing news sentiment",
    "audit_decision": "Checking whether an audit is useful",
    "code_audit_request": "Waiting for Gemini Code Execution audit",
    "builtin_tool": "Completing independent calculation audit",
    "finish_symbol": "Finalizing ticker report",
}


def _deadline_seconds(symbol_count: int) -> int:
    """Bound live operations; allow longer multi-ticker analyses within a cap."""
    try:
        proposed = int(os.getenv("UI_ANALYSIS_TIMEOUT_SECONDS", str(240 + max(0, symbol_count - 1) * 90)))
    except ValueError:
        proposed = 240
    return max(30, min(proposed, 600))


def _terminate(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2)


def run_cancellable_analysis(st, symbols: list[str], *, live: bool, days: int,
                             prompt: str, start_date: str | None,
                             end_date: str | None) -> dict:
    """Progress while running; Stop/Clear interrupts and kills the worker.

    Calling st.caption every loop provides a Streamlit cancellation point.
    Even a blocked broker or LLM HTTP call ends when its child is terminated.
    """
    request = {"symbols": symbols, "live": live, "days": days,
               "prompt": prompt, "start_date": start_date, "end_date": end_date}
    timeout = _deadline_seconds(len(symbols)) if live else 30
    progress_slot = st.empty()
    with tempfile.TemporaryDirectory(prefix="market-ui-run-") as folder:
        folder = Path(folder)
        request_file = folder / "request.json"
        response_file = folder / "response.json"
        progress_file = folder / "progress.json"
        request_file.write_text(json.dumps(request), encoding="utf-8")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        process = subprocess.Popen(
            [sys.executable, str(WORKER), str(request_file), str(response_file), str(progress_file)],
            cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=flags,
        )
        started = time.monotonic()
        stage = "Connecting to analysis services"
        try:
            while process.poll() is None:
                elapsed = time.monotonic() - started
                if elapsed > timeout:
                    raise TimeoutError(
                        f"Analysis exceeded the configured {timeout}-second safety limit. "
                        f"Last observed stage: {stage}. An external data or model request may be stalled; "
                        "no paper order was sent."
                    )
                stage = "Connecting to analysis services"
                if progress_file.exists():
                    try:
                        progress = json.loads(progress_file.read_text(encoding="utf-8"))
                        stage = STAGE_LABELS.get(progress.get("event"), progress.get("event", stage))
                        if progress.get("symbol"):
                            stage += " · " + str(progress["symbol"])
                        if progress.get("agent"):
                            stage += " · " + str(progress["agent"])
                        if progress.get("event") == "gemini_retry":
                            stage += f" · attempt {progress.get('attempt', '?')} of {progress.get('max_attempts', 3)}"
                    except (OSError, ValueError):
                        pass
                progress_slot.caption(
                    f"Running agents: {stage}. Use **Clear / Cancel** or Streamlit **Stop** to stop the run."
                )
                time.sleep(0.3)
            if not response_file.exists():
                raise RuntimeError("Analysis worker ended without returning a result. Check the terminal for errors.")
            response = json.loads(response_file.read_text(encoding="utf-8"))
            if response.get("ok") is not True:
                raise RuntimeError(str(response.get("error") or "Analysis worker failed"))
            return response["result"]
        finally:
            _terminate(process)
            progress_slot.empty()

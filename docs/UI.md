# Web page (Streamlit)

A simple local web page for the same analysis the command line runs.

## Start

```powershell
# From the repository root after creating/activating your virtual environment:
python -m pip install -e ".[dev]"  # includes Streamlit and all runtime packages
python -m streamlit run ui/app.py
```

`python -m pip install -r requirements.txt` or `requirements-ui.txt` also installs the full runtime package. Dependency declarations are centralized in `pyproject.toml`.

The browser opens at http://localhost:8501.

## Modes

| Mode | Data | Keys needed |
|---|---|---|
| Demo (default) | Synthetic, offline | None |
| Live | Real Gemini + Alpaca PAPER plus automatic QQQ/SQQQ news sentiment | `.env` (never typed on the page) |

Live mode also needs a tick-box confirmation. **News & Sentiment is on automatically in live mode:** there is no extra checkbox or CLI flag. Unsupported tickers and unavailable news show `UNKNOWN`; demo mode never contacts the news API.

## Safety

- The page only calls `MultiAgentOrchestrator.analyze()`, so every guardrail still applies
  (prompt check, output filter, final report check, clean traces).
- No buy/sell buttons. Paper orders stay in the command line with `--confirm-paper`.
- One page: ticker buttons, mode, question box, Run, market/position/news/risk panels, optional history, and JSON download.
- Rejected prompts and missing keys show a red message; nothing runs.
- Each run saves a trace in `traces/` (`trace_ui_*.json`, ignored by Git).

## Files

`ui/app.py` (page), `ui/runner.py` (thin helper), `ui/history.py` (SQLite), `pyproject.toml` (includes Streamlit), and `requirements-ui.txt` (compatibility alias).

## Panels (matches Section 5.2 of the specification)
Market Overview, Paper Portfolio, News & Sentiment, Risk & Validation, Manual Paper Orders (preview only), Trace.
The order panel calls the existing `preview_limit_order` checks only. Submitting a paper order stays in the command line
(`paper-order ... --confirm-paper`, plus `ENABLE_PAPER_ORDERS=true`). Demo mode previews against the synthetic account.

## Optional run history (SQLite)
`ui/history.py` keeps a small local record of runs in `traces/run_history.db` (already outside Git). Tick/untick
"Save runs to local history" under More options. Stored: time, mode, tickers, status and indicators per ticker, the
filtered report, and short events (blocked prompts, order previews). Not stored: the question text (length only),
account balances or holdings, API keys. Only Python writes to it; no agent can read or write it. It is a new file and
changes no project code.

### Long-running requests and cancellation

The Streamlit page runs each analysis in a separate Python worker process rather
than blocking the Streamlit script inside a Gemini/Alpaca call. The parent checks
for completion approximately every 0.3 seconds, showing the most recently
recorded orchestration stage. **Clear / Cancel** and Streamlit's **Stop** trigger
a rerun/stop; the parent terminates the worker in its `finally` block. This is
an actual cancellation of the analysis process, not just clearing the screen.

If an external service hangs or becomes very slow, a Python-enforced run deadline
terminates the worker and displays an error instead of leaving the spinner up
indefinitely. The default is 240 seconds for one ticker plus 90 seconds for
each additional ticker (up to 600 seconds). To change it, set
`UI_ANALYSIS_TIMEOUT_SECONDS` in the process environment (30–600 seconds).

Demo remains offline. The UI worker calls only the analysis pipeline; it never
imports or submits orders. A canceled analysis may have made read-only external
API requests, and canceled runs don't produce a completed report. Use the
PowerShell terminal running Streamlit to inspect underlying stack traces if
problems recur.

### Recovering from Gemini high-demand errors

If Gemini responds with `503 UNAVAILABLE`, the service is busy. This does not
invalidate historical prices returned by Alpaca or Python-computed indicators.
The analysis agents, Gemini Code Execution audit, and News Sentiment's Gemini
HTTP endpoint each retry transient 502/503/504 errors **up to three total
attempts** (backoff: 1 and 2 seconds). The Streamlit progress panel shows
`Gemini is busy; retrying this model request` and the attempt number for
analysis-agent/audit retries. Corresponding `gemini_retry` trace events are
recorded. News sentiment retries are internal to its HTTP client; if they are
exhausted, the news panel reports `UNKNOWN` and the provider status identifies
an error. No 429 quota errors are retried, and canceled runs remain cancelable.

When repeated high-demand errors persist, the UI intentionally displays
`LLM interpretation unavailable; deterministic results retained`. The Python
calculations and paper account snapshot remain valid independently of Gemini.
Changing to Demo mode is a quick way to verify the UI without external APIs.

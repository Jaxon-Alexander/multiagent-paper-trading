# Multi-Agent Market & Paper-Position Analyzer

Team project for **Alpaca paper-market research**, portfolio/position analysis, and a **Streamlit web interface**. It supports arbitrary valid US stock/ETF symbols; **QQQ** and **SQQQ** are the primary demos. Research output is advisory only: **agents cannot place orders**. A separate human-confirmed CLI command can place paper-only limit orders.

## What works now

- **Streamlit UI** (`ui/app.py`): multi-ticker selection, questions, synthetic/live mode, market and position panels, news sentiment, risk and audit details, manual **order previews only**, trace viewer, JSON download, and optional local SQLite run history.
- **CLI** (`python -m market_agents`): market analysis, paper portfolio inspection, limit-order previews, and separately authorized paper orders.
- **Five analysis components:** Market Data Agent, Technical Analysis Agent, Position Analysis Agent, **News & Sentiment Provider**, and Risk Validation Agent.
- **Live sentiment is enabled automatically** in both the CLI and web UI: no `--news`, `--sentiment`, or checkbox is required. The existing news provider evaluates **QQQ/SQQQ** using timestamped Alpaca news and Gemini. Other tickers currently return `UNKNOWN`, not fabricated news analysis. Any error/insufficient news also returns `UNKNOWN`.
- **Deterministic Python** owns SMA20/50, Wilder RSI14, 30-return annualized volatility, market classifications, paper position math, and final data validation. Gemini provides bounded reasoning, explanations, and risk assessment—not numerical truth.
- **Agent-driven calculation audits:** Gemini's Risk Validation Agent may request an independent Code Execution audit of SMA20, RSI14 and volatility. Python verifies eligibility and retains its authoritative calculations. There is **no `--audit` flag**.
- **Input/output guardrails:** reject high-confidence instruction overrides and credential requests; validate structured responses; screen external news evidence; redact unsafe model output. These controls reduce risk but do not guarantee complete prompt-injection prevention.

## Quick start: Windows PowerShell

Use **Python 3.12** if available (it is used in CI and has widespread dependency wheel support). The project requires Python >=3.11. Python 3.13 is also tested in CI.

```powershell
# From the repository root:
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pip check
python -m streamlit --version
Copy-Item .env.example .env
```

**One install command (`pip install -e ".[dev]"`) installs all runtime dependencies including Streamlit**, plus pytest. The dependency source of truth is `pyproject.toml`. `requirements.txt` and `requirements-ui.txt` are compatible aliases for the standard runtime install. Alternatively, run `powershell -ExecutionPolicy Bypass -File scripts/install.ps1` to create a virtual environment and install/test dependencies automatically (uses the available default `python`; see script notes).

Edit `.env` with your keys before live mode:

| Key | Used for |
| --- | --- |
| `GEMINI_API_KEY` | Analysis agents, News & Sentiment provider, optional Code Execution audit |
| `GEMINI_MODEL` | Gemini model identifier; use a model available to your API key |
| `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` | Historical IEX prices and Alpaca News API |
| `ALPACA_PAPER_API_KEY`, `ALPACA_PAPER_SECRET_KEY` | Read-only paper account/positions; manual paper orders if separately enabled |
| `ENABLE_PAPER_ORDERS` | Default `false`; **never required for analysis or UI order previews** |

**Do not commit or share `.env`, API credentials, real account data, or trace files.** No keys are entered in the browser. If you don't have Python 3.12, create the environment with a supported installed interpreter instead, e.g., `python -m venv .venv`.

### Launch the Streamlit web UI

```powershell
python -m streamlit run ui/app.py
```

Open the local URL printed by Streamlit (normally `http://localhost:8501`). The page starts in **Demo (safe)** mode, where no Alpaca, Gemini, or news API calls occur. Select **Live (Gemini + Alpaca paper)** and acknowledge the confirmation box to use actual data and **automatically run news sentiment for QQQ/SQQQ**. The web UI never submits an order, but it can preview one using the existing Python checks.

The **History** tab stores opt-in, locally redacted run records in `traces/run_history.db`. It does not persist the raw user question or full account holdings. `traces/` is excluded from Git; review any exported JSON before sharing.

Details: [`docs/UI.md`](docs/UI.md).

### Command-line examples

```powershell
# Offline / synthetic (no secrets or network)
python -m market_agents analyze --symbols QQQ SQQQ --demo
python -m market_agents portfolio --demo

# Live analysis: news is automatically included for QQQ/SQQQ
python -m market_agents analyze --symbols QQQ SQQQ --days 125
python -m market_agents analyze --symbols AAPL --days 125 --prompt "Explain the technical trend and my paper position"
python -m market_agents portfolio

# Invalid / insufficient history is reported explicitly
python -m market_agents analyze --symbols QQQ --start 2026-10-10 --end 2026-10-11
```

The news provider supports **QQQ/SQQQ only** for now; other stock tickers still receive technical/position/risk analysis, with news sentiment labeled `UNKNOWN`. The provider's positive/negative label describes the **Nasdaq-100 market**, not an SQQQ long position's return. News scores are advisory and can be missing or stale.

## Paper trading (separate manual workflow)

No autonomous trading or model-executable order tool exists. To validate a **DAY LIMIT** order without submitting:

```powershell
python -m market_agents order-preview --symbol QQQ --side buy --qty 1 --limit-price 400
```

Only after reviewing the preview, and only with Alpaca **PAPER** credentials, can a human enable manual submissions in `.env` (`ENABLE_PAPER_ORDERS=true`) and explicitly run:

```powershell
python -m market_agents paper-order --symbol QQQ --side buy --qty 1 --limit-price 400 --confirm-paper
```

Risk gates include paper-only SDK mode, a maximum order notional (default $1,000), maximum position allocation (20% of account equity), positive integer quantity (1–100), buying-power checks, prevention of uncovered sells, and a fresh broker check. An accepted paper order may remain unfilled and is **not** automatically monitored or cancelled. The **Streamlit UI cannot place orders**.

## Architecture overview

```text
User (Streamlit or CLI)
  -> Python orchestrator + input guardrail
     -> Alpaca paper account snapshot / historical IEX bars
     -> Market Data Agent (Gemini)
     -> deterministic Python indicator and position calculations
     -> Technical Analysis Agent (if prices exist)
     -> Position Analysis Agent (if holding exists)
     -> News & Sentiment Provider (live by default for QQQ/SQQQ)
     -> Risk Validation Agent (may request independent Code Execution audit)
     -> final JSON output guardrail -> UI/CLI report and trace

Separate user-authorized CLI: order-preview -> paper-order --confirm-paper
```

Individual agent steps are conditionally skipped if required data is unavailable. Sentiment failures degrade to `UNKNOWN`, without changing trusted prices or financial calculations. Live sentiment can increase Gemini/Alpaca API usage, including on multi-ticker analysis.

## Repository layout

```text
src/market_agents/                  # primary Python package
  agents.py                          # four Gemini analysis agent roles
  orchestrator.py                    # shared state, routing, news default, trace
  indicators.py / broker.py          # deterministic calculation, Alpaca market and paper API
  extensions/news_sentiment.py       # implemented Alpaca News/Gemini sentiment provider
  extensions/sentiment.py            # provider interface and safe UNKNOWN fallback
  guardrails.py / gemini.py          # input/output security and JSON gateway
  audit.py                           # conditional Gemini Code Execution verifier
  cli.py                             # command-line entry point
ui/app.py                            # Streamlit front-end
ui/runner.py                         # calls orchestrator (no trading execution)
ui/history.py                        # SQLite history, under traces/
docs/UI.md                            # UI instructions
 docs/NEWS_SENTIMENT.md              # sentiment contract, limits and behavior
 docs/ARCHITECTURE.md                # agent responsibilities and orchestration
 docs/GUARDRAILS.md                  # trust boundaries and safety checks
 docs/TEAMMATE_GUIDE.md              # collaboration and extension instructions
scripts/install.ps1                  # optional one-command PowerShell setup
pyproject.toml                       # authoritative runtime + test dependencies
requirements.txt / requirements-ui.txt  # compatibility install aliases
.github/workflows/test.yml          # offline CI tests
```

## Test and collaboration workflow

```powershell
python -m pip check
python -m pytest -q
python -m market_agents analyze --symbols QQQ SQQQ --demo
python -m streamlit --version
```

Tests run **without credentials or network access**. GitHub Actions checks Python 3.12 and 3.13. UI startup with a browser and actual **live** Alpaca/Gemini calls must be validated locally with your own credentials; offline unit tests do not guarantee provider uptime.

Use feature branches and pull requests (`feature/web-ui`, `feature/news-sentiment`, etc.). Review changes to broker order gates with another team member. Keep `main` stable and never commit `.env`, caches, `.venv`, `traces`, or paper-account snapshots.

## Limitations

- No automatic strategies, order execution loops, trade recommendations, backtesting, or paper-order monitoring.
- Stock/ETF prices are **historical Alpaca IEX bars** (not a complete consolidated exchange feed). Paper position marks may have different timestamps.
- News sentiment currently covers **only QQQ/SQQQ**; it is derived from screened, timestamped news and can return `UNKNOWN` on error, stale data or unavailable evidence.
- SQQQ targets **-3× DAILY** Nasdaq-100 performance, not -3× over arbitrary holding periods. QQQ/SQQQ holdings cannot be assumed to be a stable hedge.
- Risk thresholds (RSI, volatility, allocation) are project conventions, not investment recommendations.
- Guardrails and audits reduce risk but are not a guarantee against every injection, misinformation, or API failure.


### Gemini high-demand (HTTP 503) recovery

Live analyses make several read-only Gemini requests: four analysis roles,
News & Sentiment, and occasionally an independent Code Execution audit. Every
Gemini request now has a **three-attempt total limit** (one original call, up
to two retries) for transient 502/503/504 errors, with 1-second then 2-second
backoff. The Google SDK's nested automatic retry is limited to one attempt to
avoid unexpectedly multiplying calls. The news provider uses the same retry
policy with its HTTP endpoint. Retried analysis-agent and audit requests
appear in the JSON trace as `gemini_retry` events, and Streamlit displays a
retry status. A 429 `RESOURCE_EXHAUSTED` quota response, invalid credentials,
invalid JSON, or a rejected model response is not retried.

Retries **do not guarantee success**: if high demand persists, the app keeps
Alpaca data and Python indicators, marks LLM-derived interpretation/sentiment
as unavailable (`UNKNOWN` where appropriate), and reports uncertainty rather
than inventing results. Cancellation and the Streamlit run deadline remain
active even during backoff and API calls. The retry setting does not authorize
paper-order placement.

### Live analysis appears stuck?

The Streamlit UI now runs analysis in an isolated process. **Clear / Cancel** or
Streamlit's **Stop** terminates that process even when an external API is blocked.
The UI shows the most recent agent stage, and an automatic run deadline prevents
indefinite loading (default 240 seconds for one ticker, longer for multiple).
Set `UI_ANALYSIS_TIMEOUT_SECONDS` to 30–600 to change the deadline.
Try `Demo (safe)` first; if it finishes but Live does not, inspect the terminal
for Gemini, Alpaca, and news API errors. The UI never submits an order.

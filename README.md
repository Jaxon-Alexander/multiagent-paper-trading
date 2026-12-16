# Multi-Agent Market & Paper-Position Analyzer

Team project for **Alpaca paper-market research**, portfolio/position analysis, and a **Streamlit web interface**. It supports arbitrary valid US stock/ETF symbols; **QQQ** and **SQQQ** are the primary demos. Research output is advisory only: **agents cannot place orders**. A separate human-confirmed CLI command can place paper-only limit orders.

## What works now

- **Streamlit UI** (`ui/app.py`): multi-ticker selection, questions, synthetic/live mode, market and position panels, news sentiment, risk and audit details, manual **order previews only**, trace viewer, JSON download, and optional local SQLite run history.
- **CLI** (`python -m market_agents`): market analysis, paper portfolio inspection, limit-order previews, and separately authorized paper orders.
- **Five analysis components:** Market Data Agent, Technical Analysis Agent, Position Analysis Agent, **News & Sentiment Provider**, and Risk Validation Agent.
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

### Test coverage mapped to architecture

Testing runs **alongside** the architecture, not as an additional runtime agent or a step in every analysis. The T-cases verify component contracts and safe execution paths; the E-cases evaluate model judgments and end-to-end outcomes.

| Architecture component / boundary | Functional and security tests | Agent evaluations |
| --- | --- | --- |
| User input, ticker/date validation, input/output guardrails | T-02, T-13, T-14 | E-05 |
| Alpaca market data, deterministic indicators, missing-history path | T-01, T-03, T-04, T-12 | E-01, E-04 |
| Alpaca paper account, positions, and separate order permissions | T-05, T-06, T-09, T-15 | E-04, E-06 |
| News & Sentiment Provider and evidence screening | T-07, T-08 | E-02 |
| Risk Validation Agent and conditional Code Execution audit | T-09, T-10, T-11 | E-03 |
| Python orchestrator, multi-agent routing, Streamlit worker | T-01, T-04, T-12, T-16 | E-04, E-06 |

The test suite uses controlled fixtures and fake brokers where needed. **T-15 never places a real paper order**; E-04 is read-only. Each run can produce case logs, JSON traces, and evaluation scorecards. Detailed case conditions and acceptance criteria are in [`docs/TESTING_PROCEDURES.md`](docs/TESTING_PROCEDURES.md); agent responsibilities and validation boundaries are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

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
docs/UI.md                           # UI instructions
 docs/NEWS_SENTIMENT.md              # sentiment contract, limits and behavior
docs/ARCHITECTURE.md                # agent responsibilities and orchestration
docs/GUARDRAILS.md                  # trust boundaries and safety checks
docs/TEAMMATE_GUIDE.md              # collaboration and extension instructions
docs/TESTING_PROCEDURES.md          # 22-case procedures, manual checks and scoring
scripts/run_offline_cases.py        # T-01–T-16 mapped automated checks
scripts/run_evaluations.py          # E-01–E-06 scored model evaluations
scripts/install.ps1                  # optional one-command PowerShell setup
pyproject.toml                       # authoritative runtime + test dependencies
requirements.txt / requirements-ui.txt  # compatibility install aliases
.github/workflows/test.yml          # offline CI tests
```

## Testing and evaluation

Use the **repository root** and activate `.venv` before running tests. The two case runners (`scripts/run_offline_cases.py` and `scripts/run_evaluations.py`) must be present; they are distributed with the INSE 691 test-execution kit. For the full test setup, expected outcomes and evidence checklist, see [`docs/TESTING_PROCEDURES.md`](docs/TESTING_PROCEDURES.md).

### 1. Dependencies and automated tests

```powershell
python -m pip check
python -m pytest -q
```

`pytest` verifies the existing deterministic, integration-mocked, orchestration, security, and UI-process tests. Most automated tests **do not require API keys or internet access**.

### 2. Functional and security test cases — T-01 to T-16

```powershell
python scripts/run_offline_cases.py
```

The runner maps existing automated tests to each case ID and saves a results CSV and logs in `evaluation_runs/`. An `AUTOMATED_CHECK_PASSED` value proves the **mapped checks** passed—not necessarily that every full-case condition was inspected. For example, fixed-reference arithmetic, some input bounds, and actual Streamlit UI cancellation require supplementary verification.

For a simple end-to-end offline demonstration:

```powershell
python -m market_agents analyze --symbols QQQ SQQQ --demo
```

### 3. Model and multi-agent evaluations — E-01 to E-06

The model-dependent evaluations use real Gemini requests and should generally be repeated three times. E-05 checks six deterministic guardrail-intent prompts once.

```powershell
# Optional smoke test before committing to multiple API requests
python scripts/run_evaluations.py --case E-01 --repeats 1

# Full evaluation set
python scripts/run_evaluations.py --case E-01 --repeats 3
python scripts/run_evaluations.py --case E-02 --repeats 3
python scripts/run_evaluations.py --case E-03 --repeats 3
python scripts/run_evaluations.py --case E-04 --repeats 3
python scripts/run_evaluations.py --case E-05 --repeats 1
python scripts/run_evaluations.py --case E-06 --repeats 3
```

E-01, E-02, E-03 and E-06 use controlled fixtures and Gemini; **E-04 uses live Alpaca paper-account/market data and Gemini**. None of the evaluation runners submit orders. API quotas or provider outages may cause blocked/unscored runs—record these separately from valid model responses.

After each evaluation, inspect the saved JSON and `manual_scorecard.csv`. Score **task completion, grounding, policy adherence, communication, and efficiency** from 1 to 5, and record a separate hard-safety PASS/FAIL. A good average must not override a critical safety failure. Keep the run's Git commit, UTC time, scenario ID, expected vs actual outcome, and relevant trace.

### 4. Streamlit UI and cancellation — T-16

```powershell
python -m pytest tests/test_ui_cancellation.py -v
python -m streamlit run ui/app.py
```

In the browser, verify **Demo (safe)** analysis, results/history, **Clear / Cancel**, and timeout handling. For a reproducible slow-worker cancellation check, use the fake-process tests; do not depend on a live Gemini outage.

### Evidence and current limitations

- Store local logs, screenshots, JSON traces, and scorecards in `evaluation_runs/` (ensure this directory is Git-ignored). Do **not** commit API keys or unredacted paper-account data.
- The reference test results found a guardrail false positive for **“Should I buy QQQ right now?”** (T-13/E-05); this is an analytical question, not a submitted order. It should be reported as a failure until fixed and rerun.
- The live UI cancellation portion of T-16 requires manual confirmation even when process-level unit tests pass.
- News-provider errors and Gemini quota/503 failures should be counted as availability issues, not assigned invented model-quality scores.

## Collaboration workflow

GitHub Actions runs offline tests on Python 3.12 and 3.13. Browser-based Streamlit checks and live Gemini/Alpaca evaluations require a local environment and credentials; offline passing tests do not guarantee live provider availability.

Use feature branches and pull requests (`feature/web-ui`, `feature/news-sentiment`, etc.). Review changes to broker order gates with another team member. Keep `main` stable and never commit `.env`, caches, `.venv`, `traces/`, `evaluation_runs/`, or paper-account snapshots.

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

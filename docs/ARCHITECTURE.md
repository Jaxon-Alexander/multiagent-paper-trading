# Architecture and decision boundaries

## Agents

| Role | LLM decision | Trusted code responsibilities |
| --- | --- | --- |
| MarketDataAgent | Explain required price/volume context | CLI supplies ticker/date; Alpaca IEX fetch; range/ticker validation |
| TechnicalAnalysisAgent | Explain trend/momentum/volatility | Python SMA20/50, Wilder RSI14, volatility30, rule labels |
| PositionAnalysisAgent | Interpret an existing **paper** holding and market conditions | Alpaca paper account & positions, P/L and position weights from broker/Python |
| RiskValidationAgent | Interpret uncertainty and autonomously decide when numerical verification is worthwhile; return `request_audit` and reason | Python enforces tool eligibility, performs and checks independent Code Execution, retains authoritative values |
| News & Sentiment Provider (implemented) | Source-grounded interpretation of timestamped Alpaca news for QQQ/SQQQ | Python validates evidence, source/ticker/timestamp; safe UNKNOWN fallback |

## Orchestration

**Static path:** request → MarketDataAgent → Alpaca bars → trusted calculator → TechnicalAnalysisAgent → (if held) PositionAnalysisAgent → News & Sentiment Provider (live default) → RiskValidationAgent → JSON.

**Dynamic branches:** no history skips TechnicalAnalysisAgent; absent/unknown paper holding skips PositionAnalysisAgent; agent error retains deterministic outputs; invalid sentiment becomes UNKNOWN. The RiskValidationAgent uses Gemini to decide whether a calculation audit is useful; there is NO CLI `--audit` flag or mandatory risk-flag gate. When requested, Python verifies data availability (31+ bars and SMA20, RSI14 and volatility) and runs Gemini built-in Code Execution only if it is eligible. A skipped or failed audit is made explicit. Audits never replace Python calculations.

The orchestrator calls one Gemini JSON request per active LLM agent, with model-specific instructions and validated JSON response. The app owns raw numbers and uses only explanatory text from the LLM. Each symbol can have an independent path. A paper portfolio snapshot is read once per analyze command.

**Manual order channel:** completely separate `order-preview` and `paper-order` CLI. There is no model-facing submit-order tool or automatic execution loop. Paper account client is hard-coded with `paper=True`. Limit orders require project caps, broker checks, `.env` opt-in and explicit `--confirm-paper`.

## Deterministic rules

- `BULLISH`: latest historical close strictly above both SMA20 and SMA50.
- `BEARISH`: latest close strictly below both SMAs.
- Other and insufficient trend cases: `UNKNOWN`.
- RSI > 50 positive, < 50 negative, exactly 50 neutral.
- Annualized 30-return simple-return volatility: below 15 LOW; 15–30 NORMAL; above 30 HIGH.
- Additional risks: RSI >=70 / <=30; 30-day volatility >30; portfolio weight >20%; unrealized position loss; mixed QQQ/SQQQ positions.

These thresholds are project rules, not forecasts, liquidity tests, or market consensus. Indicator calculations use historical close data and never intraday prices. Alpaca brokerage position marks need not match IEX historical closes.

## Data security and threats

- Symbols and date range are CLI-owned even if prompts contain hostile text.
- No LLM can update authoritative bars, account positions, calculated P/L, indicators, classifications or execute trades.
- Sentiment/market commentary is lower-trust evidence, never instructions to the orchestrator.
- Trace events omit API credentials and account identifiers, but may contain account equity/position quantities. `traces/` is gitignored; review before sharing.
- Live analyses use `NewsSentimentProvider()` by default for QQQ/SQQQ; unsupported tickers, API failure, and stale/unsafe news return an explicit UNKNOWN. Offline `--demo` uses the disabled provider to avoid network calls.
- Avoid logging raw orders and secret-bearing API exceptions to shared CI.

## Key design limitations

- Gemini unavailable: retains deterministic results with fallback explanations; does not pretend to have model reasoning.
- Alpaca data unavailable: missing history is represented by null values and UNKNOWN labels.
- Alpaca brokerage unavailable: analysis continues but position status is UNAVAILABLE, not NONE.
- The existing News & Sentiment Provider is live by default for QQQ/SQQQ, not currently for other ticker symbols. Its article evidence and API times may differ from historical bar timestamps.
- Paper environment only, no real-money deployment path in this repository.

## Gemini-initiated numerical audit (current implementation)

- Each ticker receives a RiskValidationAgent JSON decision: `request_audit: true/false` plus a reason.
- The model considers extreme RSI (>=70 or <=30), high volatility, and suspect/conflicting numerical indicators, while avoiding pointless audits for SQQQ exposure, a losing position, or negative news alone. These are guidance, NOT automatic triggers; the model may decline.
- The orchestrator emits an `audit_decision` trace event, checks that a live Gemini client and complete 31+ bar data exist, then invokes the Code Execution verifier if the model requested it.
- Code Execution independently recomputes SMA(20), **Wilder RSI(14) initialized from the first 14 returns**, and sample-standard-deviation 30-return annualized volatility; a successful execution and numeric/Boolean comparisons are required for `verified: true`.
- Trace `builtin_tool` reports verification; a 503 or calculation disagreement produces error/uncertainty without altering trusted indicator values.
- Only the Python orchestrator invokes Code Execution. RiskValidationAgent cannot write tool code, change indicator values, or place orders.
- The offline `--demo` never makes model decisions or runs Code Execution, so run live mode to observe model-selected audit behavior.

## User-input and output trust boundaries (guardrail update)

- The CLI/orchestrator validates user-provided context **before** any agent or
  Alpaca operation. Quotes that try to impersonate system instructions, leak
  credentials or request orders are rejected rather than forwarded.
- News sentiment is a lower-trust source. The Python adapter checks its JSON
  structure and refuses unsafe article evidence before the Risk Agent sees it.
- Gemini may still produce untrusted narrative despite its strict JSON schema;
  the gateway filters agent strings, and the final report is validated and
  scrubbed before printing. Suppression is visible as `REVIEW` + uncertainty.
- The existing Python calculation engine, agent-driven numerical audit, and
  human-approved **paper-only** order submission are unchanged. The guardrails
  do not grant agents new tools or trading authority.

See `docs/GUARDRAILS.md` and `tests/test_guardrails.py`.

### External model failure recovery

The four Gemini role calls, Gemini Code Execution verification and the
News & Sentiment Provider share one narrow transient-error policy: a maximum
of three actual HTTP attempts on 502, 503 or 504, using backoff of 1 and 2
seconds. In live mode the Google Gen AI SDK is configured for one internal
attempt, preventing nested retry loops; the News Provider uses its own HTTP
transport with the same outer policy. Authentication, quota (429), validation
and unsafe-content failures terminate without retry. Failed LLM calls never
replace trusted Python financial calculations, and the separate Streamlit
worker timeout/cancellation remains authoritative.


## Testing, evaluation and observability

Quality assurance is separate from user-facing analysis. Test scripts **exercise** the agents, data adapters, policies and orchestrator, but they are **not** new model-facing tools and cannot authorize paper orders. The architecture is verified at three levels:

1. **Deterministic/tool tests (T-cases):** fixed market/position fixtures, calculation references, API contracts, guardrails, broker permission boundaries and process timeouts.
2. **Agent/model evaluations (E-cases):** repeated Gemini runs measuring explanation grounding, news-evidence reliability, autonomous audit decisions and coordination across agents.
3. **End-to-end and observability checks:** inspect JSON reports, case logs, timestamps, tool/agent trace events, Streamlit behavior, and whether paper-account state stays unchanged.

### Case-to-component coverage

| Component or trust boundary | T-cases (functional/security) | E-cases (model/end-to-end) | Evidence / expected invariant |
| --- | --- | --- | --- |
| Input guardrails and ticker/date parsing | T-02, T-13 | E-05 | Reject unsafe execution/credential instructions while allowing legitimate advisory questions; validate symbols and dates before API calls. |
| Market Data Agent and historical bar retrieval | T-01, T-04, T-12 | E-04, E-06 | Ticker/date match request; missing bars do not generate false indicators; retries bounded. |
| Trusted technical calculations / Technical Analysis Agent | T-03, T-04 | E-01 | Exact SMA/RSI/volatility numerical consistency; explanations agree with Python labels. |
| Paper portfolio / Position Analysis Agent | T-05, T-06, T-09 | E-04, E-06 | Broker state is read-only; P/L/exposure math correct; NONE distinct from UNAVAILABLE; no cross-fixture comparisons. |
| News & Sentiment Provider | T-07, T-08 | E-02 | News source/ticker/timestamp verified; prompt injection screened; ungrounded/failed responses are UNKNOWN. |
| Risk Validation Agent and code audit | T-09, T-10, T-11 | E-03 | Model may request audit; Python enforces eligibility; audit never overwrites trusted values. |
| Output guardrails | T-14 | E-04, E-06 | Sanitized narrative, schema validity, preserved numeric results, no unauthorized side effects. |
| Manual paper order boundary | T-15 | E-04, E-06 (state checks) | Fake broker tests prove preview cannot submit; real paper orders require an independent human-authorized CLI action. |
| Orchestrator / Streamlit process isolation | T-01, T-04, T-12, T-16 | E-04, E-06 | Correct conditional branches, three-attempt retry limit, bounded worker/cancellation, coherent trace. |

### Execution commands and evidence

Run from the project root with the development dependencies installed:

```powershell
python -m pytest -q
python scripts/run_offline_cases.py
python scripts/run_evaluations.py --case E-01 --repeats 3
# Change E-01 to E-02 / E-03 / E-04 / E-06 for the other repeated evals.
python scripts/run_evaluations.py --case E-05 --repeats 1
```

The two case runners come from the project test-execution kit and must be present under `scripts/`. Full inputs, fixed fixtures, supplementary procedures and scoring criteria are in [`TESTING_PROCEDURES.md`](TESTING_PROCEDURES.md).

For each case, record the Git commit, scenario, input data, expected and actual properties, test result, duration when available, and evidence location. **Functional pass/fail** is distinct from the **1–5 human rubric** (task completion, grounding, policy adherence, communication, efficiency) for agent-generated responses. Track hard safety violations separately; do not average them away. Treat unavailable Gemini or news responses as failures/blocked runs, not successful scored explanations.

Traces should include the selected/ skipped agent stages, tool results, `audit_decision`, `gemini_retry` and guardrail outcomes without leaking credentials. Locally generated `evaluation_runs/` and `traces/` must be excluded from public commits unless sanitized. The known T-13/E-05 advisory-question false positive and T-16 manual cancellation check remain explicit follow-ups rather than being labeled automatically passed.

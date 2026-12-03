# Teammate onboarding: Multi-agent trading research project

Welcome! The News & Sentiment Agent and Streamlit UI have been integrated. This guide documents how to modify or extend agent code safely, without touching the brokerage gateway or deterministic indicator engine unnecessarily.

## Getting started

1. Install Python 3.12 and Git. Clone the repo. Run `py -3.12 -m venv .venv`, activate, and `python -m pip install -e ".[dev]"` (PowerShell). This includes Streamlit; use `python -m streamlit run ui/app.py` to open the UI.
2. Run `python -m market_agents analyze --symbols QQQ SQQQ --demo` and `python -m pytest -q` **without API keys**.
3. Create a feature branch for your changes. Do not commit `.env`, API keys, account information, or traces.
4. Read `src/market_agents/extensions/sentiment.py`, `src/market_agents/extensions/news_sentiment.py`, and `src/market_agents/contracts.py`.
5. When improving or expanding the news provider, include offline tests and documentation in your PR; do not introduce agent order-submission paths.

## Required interface

Implement a class with:

```python
class YourSentimentProvider:
    def analyze(self, ticker: str, context: dict) -> dict:
        # Return exactly this contract with credible cited/source evidence.
        return {
            "ticker": ticker,
            "label": "UNKNOWN",       # POSITIVE, NEGATIVE, NEUTRAL or UNKNOWN
            "score": None,             # optional number -1..1; null is allowed
            "source": "your_provider_name",
            "observed_at": None,       # ISO-8601 UTC timestamp or null
            "evidence": [],            # <= 5 short, attributed statements
        }
```

Use `SENTIMENT_SCHEMA` from `contracts.py`. The orchestrator checks your output and falls back to UNKNOWN if it fails. A non-UNKNOWN label must be grounded in verifiable retrieved evidence, with source, timestamp, and ticker consistency. Do not claim that your agent can fetch news without actually integrating a legitimate news/data provider.

## Current integration and extensibility

Live mode now defaults to `NewsSentimentProvider()`: CLI and Streamlit runs invoke it automatically for QQQ/SQQQ, without a flag or checkbox. Other tickers return `UNKNOWN` until coverage is extended. The `--demo` mode deliberately uses `DisabledSentimentProvider()` to keep it fully offline. For unit tests or alternative implementations, the orchestrator still accepts `sentiment=YourSentimentProvider()`; this enables dependency injection without changing the broker or technical calculations. Demo fixtures must be clearly labeled as synthetic.

## Coordination rules

- Sentiment is advisory only: no raw order submission and no overriding market or position numbers.
- Treat downloaded articles/social content as untrusted data. Prevent prompt injection.
- Do not assume that current sentiment is synchronized with historical bars or broker position marks. Include timestamps.
- Handle missing news, provider outages, rate limiting, nontrading days, stale articles, and mixed/neutral sentiment.
- Avoid scraping sites in violation of terms; use approved APIs or public datasets.
- Unit tests must run without Gemini, Alpaca, news APIs or network access. CI must pass without credentials.

## Proposed PR checklist

- Unit tests for positive, negative, neutral, unknown, invalid ticker, stale data and API failure.
- Demonstrated trace showing adapter invoked, parsed and failed safely when invalid.
- Clear provenance for each item of evidence.
- No changes to paper-order permissions, executable actions or limits.


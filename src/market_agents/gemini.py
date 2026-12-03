"""Narrow Gemini JSON gateway. Errors degrade to deterministic results, never fake data."""
from __future__ import annotations
import json
from jsonschema import validate
from .guardrails import sanitize_agent_result
from .retry import MAX_GEMINI_ATTEMPTS, call_with_gemini_retries


def ask_json(client, model: str, system: str, payload: dict, schema: dict, on_event, name: str) -> dict:
    from google.genai import types

    def issue_request():
        return client.models.generate_content(
            model=model,
            contents=json.dumps(payload, default=str, ensure_ascii=False),
            config=types.GenerateContentConfig(
                system_instruction=system, response_mime_type="application/json",
                response_json_schema=schema, temperature=0),
        )

    def report_failure(attempt: int, retry: bool, error: Exception, delay: float) -> None:
        # Report only the error category, not an arbitrary SDK body containing secrets.
        on_event("agent_error", agent=name, retry=retry, attempt=attempt,
                 error_type=type(error).__name__,
                 error="Gemini temporarily unavailable" if retry else str(error)[:250])
        if retry:
            on_event("gemini_retry", agent=name, attempt=attempt + 1,
                     max_attempts=MAX_GEMINI_ATTEMPTS, wait_seconds=delay)

    try:
        # Only transport/API exceptions are eligible for retry; invalid response
        # JSON and bad schema are not silently resent to the model.
        response = call_with_gemini_retries(issue_request, on_failure=report_failure)
    except Exception as exc:
        raise RuntimeError(f"{name} failed: {str(exc)[:280]}") from exc

    try:
        result = json.loads(response.text)
        validate(result, schema)
        result, filtered_fields = sanitize_agent_result(result)
    except Exception as exc:
        on_event("agent_output_invalid", agent=name, error_type=type(exc).__name__)
        raise RuntimeError(f"{name} returned an invalid response ({type(exc).__name__})") from exc

    if filtered_fields:
        on_event("agent_output_guardrail", agent=name, filtered_fields=filtered_fields)
    on_event("agent_response", agent=name, response=result)
    return result

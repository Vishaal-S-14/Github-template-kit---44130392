"""Groq chat-completion client, retry handling, and JSON response parsing."""

from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any

import groq
from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)

from core.config import get_groq_api_key

MODEL_NAME = "openai/gpt-oss-20b"

# gpt-oss models "think" before answering; those hidden tokens count toward
# max_tokens, so keep the reasoning short and the limit generous.
REASONING_EFFORT = "low"
CONNECTION_TEST_MAX_TOKENS = 1500
REQUEST_MAX_TOKENS = 3000

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
_PROMPT_NAMES = {
    "classify",
    "cluster_discover",
    "cluster_assign",
    "user_story",
}
_CONNECTION_ERROR_MESSAGE = ""


class LLMError(RuntimeError):
    """Raised when a Groq request or its JSON response cannot be used."""


def create_groq_client() -> groq.Groq:
    """Create a Groq client using the configured secret."""
    api_key = get_groq_api_key()
    if not api_key:
        raise LLMError("GROQ_API_KEY is missing.")
    return groq.Groq(
        api_key=api_key,
        timeout=60.0,
        max_retries=0,
    )


def get_connection_error_message() -> str:
    """Return the user-facing result from the most recent connection check."""
    return _CONNECTION_ERROR_MESSAGE


def check_connection() -> bool:
    """Verify Groq credentials with a tiny chat completion; return success."""
    global _CONNECTION_ERROR_MESSAGE
    try:
        client = create_groq_client()
        # JSON mode requires the word "JSON" to appear in the messages.
        client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "user",
                    "content": 'Reply with this JSON object only: {"status": "ok"}',
                }
            ],
            temperature=0,
            max_tokens=CONNECTION_TEST_MAX_TOKENS,
            response_format={"type": "json_object"},
            extra_body={"reasoning_effort": REASONING_EFFORT},
        )
        _CONNECTION_ERROR_MESSAGE = ""
        return True
    except AuthenticationError:
        _CONNECTION_ERROR_MESSAGE = (
            "Groq authentication failed. Verify GROQ_API_KEY in your .env "
            "file or Streamlit Secrets."
        )
    except RateLimitError:
        _CONNECTION_ERROR_MESSAGE = (
            "Groq rate limit reached. Wait briefly, then test the connection again."
        )
    except (APITimeoutError, APIConnectionError):
        _CONNECTION_ERROR_MESSAGE = (
            "Could not connect to Groq. Check your internet connection and try again."
        )
    except APIStatusError as exc:
        if exc.status_code in (401, 403):
            _CONNECTION_ERROR_MESSAGE = (
                "Groq authentication failed. Verify GROQ_API_KEY in your .env "
                "file or Streamlit Secrets."
            )
        elif exc.status_code == 429:
            _CONNECTION_ERROR_MESSAGE = (
                "Groq rate limit reached. Wait briefly, then test the connection again."
            )
        elif exc.status_code == 404:
            _CONNECTION_ERROR_MESSAGE = (
                f"Groq model '{MODEL_NAME}' was not found (HTTP 404). "
                "Update MODEL_NAME in core/llm.py to a currently supported model."
            )
        else:
            _CONNECTION_ERROR_MESSAGE = (
                f"Groq connection test failed (HTTP {exc.status_code}). Try again later."
            )
    except LLMError as exc:
        _CONNECTION_ERROR_MESSAGE = str(exc)
    return False


def load_prompt(prompt_name: str) -> str:
    """Load one of the checked-in prompt templates at request time."""
    if prompt_name not in _PROMPT_NAMES:
        raise LLMError(f"Unknown prompt template: {prompt_name}.")
    prompt_path = PROMPT_DIR / f"{prompt_name}.txt"
    try:
        return prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LLMError(f"Could not load prompt template {prompt_name}.") from exc


def _parse_json_response(content: str) -> Any:
    stripped = content.strip()
    stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"\s*```$", "", stripped)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise LLMError(
            "Groq returned invalid or non-JSON output. Please retry the analysis."
        ) from exc


def _is_json_validation_error(exc: APIStatusError) -> bool:
    """True when Groq rejected the model's output as invalid JSON (HTTP 400)."""
    return exc.status_code == 400 and "json_validate_failed" in str(exc)


def _wait_before_retry(attempt: int) -> None:
    """Back off 10s, 20s, 30s... so per-minute rate limits can reset."""
    time.sleep(10 * (attempt + 1))


def request_json(
    client: groq.Groq,
    prompt_name: str,
    payload: dict[str, Any],
    *,
    max_attempts: int = 4,
) -> Any:
    """Call Groq in JSON mode, retrying rate limits and transient failures."""
    system_prompt = load_prompt(prompt_name)
    user_message = json.dumps(payload, ensure_ascii=False)

    for attempt in range(max_attempts):
        is_last_attempt = attempt + 1 == max_attempts
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                temperature=0.1,
                max_tokens=REQUEST_MAX_TOKENS,
                response_format={"type": "json_object"},
                extra_body={"reasoning_effort": REASONING_EFFORT},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
            content = response.choices[0].message.content
            if not content or not content.strip():
                # Usually means the reasoning used up max_tokens; retry once more.
                if is_last_attempt:
                    raise LLMError("Groq returned an empty response.")
                _wait_before_retry(attempt)
                continue
            try:
                return _parse_json_response(content)
            except LLMError:
                if is_last_attempt:
                    raise
                _wait_before_retry(attempt)
                continue
        except AuthenticationError as exc:
            raise LLMError(
                "Groq authentication failed. Check the GROQ_API_KEY value."
            ) from exc
        except RateLimitError as exc:
            if is_last_attempt:
                raise LLMError(
                    "Groq rate limit persisted after retries. Wait a little and try again."
                ) from exc
            _wait_before_retry(attempt)
        except (APITimeoutError, APIConnectionError) as exc:
            if is_last_attempt:
                raise LLMError(
                    "Groq timed out or could not be reached after retries."
                ) from exc
            _wait_before_retry(attempt)
        except APIStatusError as exc:
            if exc.status_code == 429:
                if is_last_attempt:
                    raise LLMError(
                        "Groq rate limit persisted after retries. Wait a little and try again."
                    ) from exc
                _wait_before_retry(attempt)
                continue
            if _is_json_validation_error(exc):
                if is_last_attempt:
                    raise LLMError(
                        "Groq returned invalid JSON repeatedly. Please retry the analysis."
                    ) from exc
                _wait_before_retry(attempt)
                continue
            if exc.status_code in (401, 403):
                raise LLMError(
                    "Groq authentication failed. Check the GROQ_API_KEY value."
                ) from exc
            if exc.status_code == 404:
                raise LLMError(
                    f"Groq model '{MODEL_NAME}' was not found (HTTP 404). "
                    "Update MODEL_NAME in core/llm.py."
                ) from exc
            raise LLMError(
                f"Groq request failed with HTTP {exc.status_code}. Try again later."
            ) from exc

    raise LLMError("Groq request could not be completed.")

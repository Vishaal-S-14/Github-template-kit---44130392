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
        timeout=45.0,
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
        client.chat.completions.create(
            model=MODEL_NAME,
      messages=[{"role": "user", "content": "Reply with the word OK."}],
      temperature=0,
      reasoning_effort="low",
      max_tokens=1500,
      response_format={"type": "json_object"},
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


def request_json(
    client: groq.Groq,
    prompt_name: str,
    payload: dict[str, Any],
    *,
    max_attempts: int = 3,
) -> Any:
    """Call Groq in JSON mode, retrying rate limits and transient timeouts."""
    system_prompt = load_prompt(prompt_name)
    user_message = json.dumps(payload, ensure_ascii=False)

    for attempt in range(max_attempts):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
            content = response.choices[0].message.content
            if not content or not content.strip():
                raise LLMError("Groq returned an empty response.")
            return _parse_json_response(content)
        except AuthenticationError as exc:
            raise LLMError(
                "Groq authentication failed. Check the GROQ_API_KEY value."
            ) from exc
        except RateLimitError as exc:
            if attempt + 1 == max_attempts:
                raise LLMError(
                    "Groq rate limit persisted after retries. Wait a little and try again."
                ) from exc
            time.sleep(min(2**attempt, 8))
        except (APITimeoutError, APIConnectionError) as exc:
            if attempt + 1 == max_attempts:
                raise LLMError(
                    "Groq timed out or could not be reached after retries."
                ) from exc
            time.sleep(min(2**attempt, 8))
        except APIStatusError as exc:
            if exc.status_code == 429:
                if attempt + 1 == max_attempts:
                    raise LLMError(
                        "Groq rate limit persisted after retries. Wait a little and try again."
                    ) from exc
                time.sleep(min(2**attempt, 8))
                continue
            if exc.status_code in (401, 403):
                raise LLMError(
                    "Groq authentication failed. Check the GROQ_API_KEY value."
                ) from exc
            raise LLMError(
                f"Groq request failed with HTTP {exc.status_code}. Try again later."
            ) from exc

    raise LLMError("Groq request could not be completed.")

"""Application configuration and secret loading."""

from __future__ import annotations

import os

from dotenv import load_dotenv
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


def _normalize_secret(value: object) -> str | None:
    """Trim surrounding whitespace and quote characters from a secret value."""
    if not isinstance(value, str):
        return None
    normalized = value.strip().strip("\"'").strip()
    return normalized or None


def get_groq_api_key() -> str | None:
    """Read the Groq key from Streamlit Secrets first, then local environment."""
    try:
        secret_value = st.secrets["GROQ_API_KEY"]
    except (KeyError, StreamlitSecretNotFoundError):
        secret_value = None

    normalized_secret = _normalize_secret(secret_value)
    if normalized_secret:
        return normalized_secret

    load_dotenv()
    return _normalize_secret(os.getenv("GROQ_API_KEY"))

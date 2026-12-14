"""Loading, validating, and privacy-cleaning app reviews."""

from __future__ import annotations

from io import BytesIO
import re
from typing import Final

import pandas as pd

REQUIRED_COLUMNS: Final[set[str]] = {
    "review_id",
    "app_version",
    "stars",
    "review_date",
    "review_text",
    "device",
}

_EMAIL_RE = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE
)
_HANDLE_RE = re.compile(r"(?<![\w.])@[A-Za-z0-9_]{1,30}\b")
_PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{5,}\d(?!\w)")


class DataValidationError(ValueError):
    """Raised when an uploaded review file does not meet the input contract."""


def load_reviews(csv_bytes: bytes) -> pd.DataFrame:
    """Parse and validate uploaded CSV bytes."""
    if not csv_bytes or not csv_bytes.strip():
        raise DataValidationError("The uploaded CSV is empty.")

    try:
        reviews = pd.read_csv(BytesIO(csv_bytes), dtype={"review_id": "string"})
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise DataValidationError(
            "The file could not be read as a valid CSV. Check its encoding and format."
        ) from exc

    if reviews.empty:
        raise DataValidationError("The uploaded CSV has a header but no review rows.")

    missing_columns = sorted(REQUIRED_COLUMNS.difference(reviews.columns))
    if missing_columns:
        raise DataValidationError(
            "Missing required column(s): " + ", ".join(missing_columns)
        )

    if reviews["review_id"].isna().any() or reviews["review_id"].str.strip().eq("").any():
        raise DataValidationError("review_id must not be empty.")
    if reviews["review_id"].duplicated().any():
        raise DataValidationError("review_id values must be unique.")
    if reviews["review_text"].isna().any():
        raise DataValidationError("review_text must not contain empty/null values.")

    numeric_stars = pd.to_numeric(reviews["stars"], errors="coerce")
    invalid_stars = numeric_stars.isna() | ~numeric_stars.between(1, 5)
    if invalid_stars.any():
        raise DataValidationError("stars must be numeric values from 1 to 5.")

    reviews["review_id"] = reviews["review_id"].astype(str)
    reviews["stars"] = numeric_stars.astype(float)
    reviews["app_version"] = reviews["app_version"].fillna("Unknown").astype(str)
    reviews["device"] = reviews["device"].fillna("Unknown").astype(str)
    return reviews


def scrub_personal_data(text: str) -> str:
    """Replace email addresses, @handles, and phone-number-like sequences."""
    scrubbed = _EMAIL_RE.sub("[EMAIL]", text)
    scrubbed = _HANDLE_RE.sub("[USERNAME]", scrubbed)

    def replace_phone(match: re.Match[str]) -> str:
        digits = sum(character.isdigit() for character in match.group())
        return "[PHONE]" if 7 <= digits <= 15 else match.group()

    return _PHONE_RE.sub(replace_phone, scrubbed)


def clean_reviews(reviews: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with personally identifying text removed."""
    cleaned = reviews.copy()
    cleaned["cleaned_review_text"] = cleaned["review_text"].astype(str).map(
        scrub_personal_data
    )
    return cleaned

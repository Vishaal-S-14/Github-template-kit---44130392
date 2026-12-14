"""Run deterministic, API-free sample checks for the test-log scenarios."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.backlog import build_backlog
from core.data import DataValidationError, clean_reviews, load_reviews

VALID = {
    "review_id": "S1",
    "app_version": "3.4.1",
    "stars": 4,
    "review_date": "2026-01-01",
    "review_text": "Please add dark mode and calendar sync.",
    "device": "Android",
}


def csv_bytes(rows: list[dict[str, object]]) -> bytes:
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def _validate(input_bytes: bytes) -> pd.DataFrame:
    return clean_reviews(load_reviews(input_bytes))


def run_checks() -> list[tuple[str, bool, str]]:
    """Exercise sample input edge cases without making any Groq requests."""
    results: list[tuple[str, bool, str]] = []

    try:
        multiple = _validate(csv_bytes([VALID]))
        results.append(
            (
                "Two-feature request",
                "cleaned_review_text" in multiple.columns,
                "Valid review passed; LLM multi-cluster behavior requires app run.",
            )
        )
    except DataValidationError as exc:
        results.append(("Two-feature request", False, str(exc)))

    try:
        multilingual = _validate(
            csv_bytes([{**VALID, "review_text": "Por favor, añade modo oscuro."}])
        )
        results.append(("Spanish-language review", len(multilingual) == 1, "Accepted"))
    except DataValidationError as exc:
        results.append(("Spanish-language review", False, str(exc)))

    pii = _validate(
        csv_bytes(
            [
                {
                    **VALID,
                    "review_text": "Thanks @maya, contact a@example.com at 415-555-0101",
                }
            ]
        )
    )
    masked = pii.loc[0, "cleaned_review_text"]
    pii_passed = all(value not in masked for value in ("@maya", "a@example.com", "415"))
    results.append(("Username/email/phone review", pii_passed, masked))

    short = _validate(csv_bytes([{**VALID, "review_text": "OK"}]))
    results.append(("Very short review", len(short) == 1, "Accepted"))

    try:
        _validate(b"")
        results.append(("Empty file", False, "Unexpectedly accepted"))
    except DataValidationError as exc:
        results.append(("Empty file", "empty" in str(exc).lower(), str(exc)))

    missing = pd.DataFrame(
        [{key: value for key, value in VALID.items() if key != "device"}]
    )
    try:
        _validate(missing.to_csv(index=False).encode("utf-8"))
        results.append(("Missing column", False, "Unexpectedly accepted"))
    except DataValidationError as exc:
        results.append(("Missing column", "device" in str(exc), str(exc)))

    try:
        _validate(csv_bytes([{**VALID, "stars": 7}]))
        results.append(("Out-of-range stars", False, "Unexpectedly accepted"))
    except DataValidationError as exc:
        results.append(("Out-of-range stars", "stars" in str(exc), str(exc)))

    try:
        _validate(csv_bytes([VALID, VALID]))
        results.append(("Duplicate review IDs", False, "Unexpectedly accepted"))
    except DataValidationError as exc:
        results.append(("Duplicate review IDs", "unique" in str(exc), str(exc)))

    five_star = _validate(
        csv_bytes(
            [
                {**VALID, "stars": 5},
                {**VALID, "review_id": "S2", "stars": 5},
            ]
        )
    )
    results.append(
        (
            "All-5-star file",
            bool((five_star["stars"] == 5).all()),
            f"Accepted {len(five_star)} reviews; average={five_star['stars'].mean():.1f}",
        )
    )

    split_reviews = pd.DataFrame(
        [
            {
                "review_id": "S1",
                "app_version": "3.4.1",
                "stars": 4.0,
                "device": "Android",
                "cleaned_review_text": "Feature A",
            },
            {
                "review_id": "S2",
                "app_version": "3.4.0",
                "stars": 2.0,
                "device": "iOS",
                "cleaned_review_text": "Feature A",
            },
        ]
    )
    split_assignments = pd.DataFrame(
        [
            {"review_id": "S1", "title": "Feature A", "type": "Feature"},
            {"review_id": "S2", "title": "Feature A", "type": "Feature"},
        ]
    )
    backlog = build_backlog(split_assignments, split_reviews)
    count = int(backlog.iloc[0]["request_count"])
    results.append(("Version/device split counting", count == 2, f"request_count={count}"))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list",
        action="store_true",
        help="list the scenarios covered by this offline sample runner",
    )
    args = parser.parse_args()
    if args.list:
        for number, (name, _, _) in enumerate(run_checks(), start=1):
            print(f"{number}. {name}")
        return 0

    checks = run_checks()
    print(f"{'Sample':32} {'Result':8} Actual")
    print("-" * 100)
    for name, passed, actual in checks:
        print(f"{name:32} {'PASS' if passed else 'FAIL':8} {actual}")
    return 0 if all(passed for _, passed, _ in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())

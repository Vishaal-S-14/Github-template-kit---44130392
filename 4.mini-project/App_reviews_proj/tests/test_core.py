"""Focused tests for data validation, privacy cleaning, and pandas counts."""

from __future__ import annotations

import pandas as pd
import pytest
from groq import Groq

from core.backlog import build_backlog, filter_backlog_by_type
from core.config import get_groq_api_key
from core.data import (
    DataValidationError,
    clean_reviews,
    load_reviews,
    scrub_personal_data,
)
from core.llm import check_connection
from core.pipeline import (
    assign_reviews_to_clusters,
    classify_reviews,
    discover_clusters,
)


def _csv_bytes(rows: list[dict[str, object]]) -> bytes:
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def _valid_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "review_id": "R1",
        "app_version": "3.4.0",
        "stars": 4,
        "review_date": "2026-01-01",
        "review_text": "Good app",
        "device": "Android",
    }
    row.update(overrides)
    return row


def test_load_reviews_accepts_valid_csv() -> None:
    reviews = load_reviews(_csv_bytes([_valid_row()]))
    assert reviews.loc[0, "review_id"] == "R1"
    assert reviews.loc[0, "stars"] == 4.0


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "empty"),
        (b"review_id,stars\nR1,5\n", "Missing required column"),
        (_csv_bytes([_valid_row(stars=6)]), "stars must be numeric"),
        (_csv_bytes([_valid_row(), _valid_row()]), "must be unique"),
        (_csv_bytes([_valid_row(review_text=None)]), "review_text"),
    ],
)
def test_load_reviews_rejects_invalid_csv(content: bytes, message: str) -> None:
    with pytest.raises(DataValidationError, match=message):
        load_reviews(content)


def test_scrub_personal_data_masks_handle_email_and_phone() -> None:
    text = "Thanks @priya, email me at user@example.com or call +1 (415) 555-0198"
    cleaned = scrub_personal_data(text)
    assert "@priya" not in cleaned
    assert "user@example.com" not in cleaned
    assert "415" not in cleaned
    assert "[USERNAME]" in cleaned
    assert "[EMAIL]" in cleaned
    assert "[PHONE]" in cleaned


def test_clean_reviews_keeps_source_unchanged() -> None:
    reviews = load_reviews(
        _csv_bytes([_valid_row(review_text="Hello @alex")])
    )
    cleaned = clean_reviews(reviews)
    assert reviews.loc[0, "review_text"] == "Hello @alex"
    assert cleaned.loc[0, "cleaned_review_text"] == "Hello [USERNAME]"


def test_backlog_counts_distinct_review_assignments_and_splits() -> None:
    reviews = pd.DataFrame(
        [
            {
                "review_id": "R1",
                "app_version": "3.4.1",
                "stars": 2.0,
                "device": "Android",
                "cleaned_review_text": "Add dark mode",
            },
            {
                "review_id": "R2",
                "app_version": "3.4.0",
                "stars": 4.0,
                "device": "iOS",
                "cleaned_review_text": "Dark theme please",
            },
        ]
    )
    assignments = pd.DataFrame(
        [
            {"review_id": "R1", "title": "Dark mode", "type": "Feature"},
            {"review_id": "R1", "title": "Dark mode", "type": "Feature"},
            {"review_id": "R2", "title": "Dark mode", "type": "Feature"},
            {"review_id": "R1", "title": "More exports", "type": "Feature"},
        ]
    )

    backlog = build_backlog(assignments, reviews)
    dark_mode = backlog[backlog["title"] == "Dark mode"].iloc[0]
    assert dark_mode["request_count"] == 2
    assert dark_mode["avg_stars"] == 3.0
    assert dark_mode["version_split"] == "3.4.0: 1, 3.4.1: 1"
    assert dark_mode["device_split"] == "Android: 1, iOS: 1"
    assert dark_mode["review_ids"] == "R1, R2"


def test_filter_backlog_by_type_uses_pandas_selection() -> None:
    backlog = pd.DataFrame(
        [{"title": "A", "type": "Bug"}, {"title": "B", "type": "Feature"}]
    )
    assert filter_backlog_by_type(backlog, "Bug")["title"].tolist() == ["A"]


def test_classification_retries_missing_ids_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[dict[str, str]]] = []

    def fake_request_json(
        _client: object, _prompt: str, payload: dict[str, object]
    ) -> dict[str, object]:
        batch = payload["reviews"]
        assert isinstance(batch, list)
        calls.append(batch)
        if len(calls) == 1:
            return {"results": [{"review_id": "R1", "label": "Bug"}]}
        return {"results": [{"review_id": "R2", "label": "Feature Request"}]}

    monkeypatch.setattr("core.pipeline.request_json", fake_request_json)
    reviews = pd.DataFrame(
        [
            {"review_id": "R1", "cleaned_review_text": "broken"},
            {"review_id": "R2", "cleaned_review_text": "add export"},
        ]
    )
    client = Groq(api_key="unit-test-key")
    classified, warnings = classify_reviews(reviews, client, batch_size=2)

    assert classified["label"].tolist() == ["Bug", "Feature Request"]
    assert len(calls) == 2
    assert calls[1] == [{"review_id": "R2", "text": "add export"}]
    assert warnings == []


def test_cluster_assignment_keeps_multiple_valid_titles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_request_json(
        _client: object, _prompt: str, _payload: dict[str, object]
    ) -> dict[str, object]:
        return {
            "assignments": [
                {
                    "review_id": "R1",
                    "titles": ["Dark mode", "Calendar sync", "Invented title"],
                }
            ]
        }

    monkeypatch.setattr("core.pipeline.request_json", fake_request_json)
    classified = pd.DataFrame(
        [
            {
                "review_id": "R1",
                "cleaned_review_text": "Add dark mode and calendar sync",
                "label": "Feature Request",
            }
        ]
    )
    assignments, warnings = assign_reviews_to_clusters(
        classified,
        [
            {"title": "Dark mode", "type": "Feature"},
            {"title": "Calendar sync", "type": "Feature"},
        ],
        Groq(api_key="unit-test-key"),
    )

    assert assignments["title"].tolist() == ["Calendar sync", "Dark mode"]
    assert len(warnings) == 1
    assert "unknown cluster title" in warnings[0]


def test_cluster_discovery_samples_bugs_and_features(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_payload: dict[str, object] = {}

    def fake_request_json(
        _client: object, _prompt: str, payload: dict[str, object]
    ) -> dict[str, object]:
        captured_payload.update(payload)
        return {"items": [{"title": "Login crash", "type": "Bug"}]}

    monkeypatch.setattr("core.pipeline.request_json", fake_request_json)
    reviews = pd.DataFrame(
        [
            {"review_id": "R1", "label": "Bug", "cleaned_review_text": "It crashes"},
            {
                "review_id": "R2",
                "label": "Feature Request",
                "cleaned_review_text": "Add dark mode",
            },
            {
                "review_id": "R3",
                "label": "Praise",
                "cleaned_review_text": "Great app",
            },
        ]
    )

    titles, warnings = discover_clusters(reviews, Groq(api_key="unit-test-key"))

    sent_reviews = captured_payload["reviews"]
    assert isinstance(sent_reviews, list)
    assert [row["review_id"] for row in sent_reviews] == ["R1", "R2"]
    assert titles == [{"title": "Login crash", "type": "Bug"}]
    assert warnings == []


def test_groq_api_key_prefers_secrets_and_strips_quotes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("core.config.st.secrets", {"GROQ_API_KEY": '  "secret-value"  '})
    monkeypatch.setenv("GROQ_API_KEY", "environment-value")
    assert get_groq_api_key() == "secret-value"


def test_groq_api_key_falls_back_to_dotenv_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("core.config.st.secrets", {})
    monkeypatch.setattr("core.config.load_dotenv", lambda: None)
    monkeypatch.setenv("GROQ_API_KEY", "' environment-value '")
    assert get_groq_api_key() == "environment-value"


def test_groq_api_key_returns_none_without_configured_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("core.config.st.secrets", {})
    monkeypatch.setattr("core.config.load_dotenv", lambda: None)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert get_groq_api_key() is None


def test_connection_check_uses_small_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeCompletions:
        def __init__(self) -> None:
            self.arguments: dict[str, object] = {}

        def create(self, **kwargs: object) -> object:
            self.arguments = kwargs
            return object()

    completions = FakeCompletions()
    fake_client = type(
        "FakeClient",
        (),
        {
            "chat": type(
                "FakeChat",
                (),
                {"completions": completions},
            )(),
        },
    )()
    monkeypatch.setattr("core.llm.create_groq_client", lambda: fake_client)

    assert check_connection() is True
    assert completions.arguments["model"] == "llama-3.3-70b-versatile"
    assert completions.arguments["max_tokens"] == 5

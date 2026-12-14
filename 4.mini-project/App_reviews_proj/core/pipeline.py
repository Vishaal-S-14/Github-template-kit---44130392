"""Classification, cluster discovery/assignment, and user-story generation."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Callable

import pandas as pd
import groq

from core.backlog import build_backlog
from core.llm import LLMError, request_json

ProgressCallback = Callable[[float, str], None]
CLASSIFICATION_LABELS = {"Bug", "Feature Request", "Praise", "Other"}
ASSIGNMENT_BATCH_SIZE = 20
DISCOVERY_SAMPLE_SIZE = 100


@dataclass
class AnalysisResult:
    """All tabular outputs and generated stories for one analysis run."""

    reviews: pd.DataFrame
    assignments: pd.DataFrame
    backlog: pd.DataFrame
    stories: dict[str, dict[str, Any]]
    warnings: list[str]


def _get_list(response: Any, key: str) -> list[Any]:
    if isinstance(response, list):
        return response
    if isinstance(response, dict) and isinstance(response.get(key), list):
        return response[key]
    raise LLMError(f"Groq returned an unexpected JSON shape (expected '{key}').")


def classify_reviews(
    reviews: pd.DataFrame,
    client: groq.Groq,
    *,
    batch_size: int = ASSIGNMENT_BATCH_SIZE,
    progress_callback: ProgressCallback | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Classify reviews in batches, retrying missing or invalid IDs once."""
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero.")

    labels: dict[str, str] = {}
    warnings: list[str] = []
    batches = [
        reviews.iloc[start : start + batch_size]
        for start in range(0, len(reviews), batch_size)
    ]

    for batch_number, batch in enumerate(batches, start=1):
        prompt_rows = [
            {"review_id": row.review_id, "text": row.cleaned_review_text}
            for row in batch.itertuples(index=False)
        ]
        response = request_json(
            client, "classify", {"reviews": prompt_rows}
        )
        returned = _get_list(response, "results")
        requested_ids = set(batch["review_id"])
        unresolved = requested_ids.copy()
        for record in returned:
            if not isinstance(record, dict):
                continue
            review_id = str(record.get("review_id", ""))
            label = record.get("label")
            if review_id not in requested_ids:
                warnings.append(
                    f"Classification batch {batch_number}: ignored unknown review_id."
                )
                continue
            if not isinstance(label, str) or label not in CLASSIFICATION_LABELS:
                warnings.append(
                    f"Classification batch {batch_number}: invalid label for {review_id}."
                )
                continue
            labels[review_id] = label
            unresolved.discard(review_id)

        if unresolved:
            retry_rows = [
                row for row in prompt_rows if row["review_id"] in unresolved
            ]
            retry_response = request_json(
                client, "classify", {"reviews": retry_rows}
            )
            retry_records = _get_list(retry_response, "results")
            for record in retry_records:
                if not isinstance(record, dict):
                    continue
                review_id = str(record.get("review_id", ""))
                label = record.get("label")
                if (
                    review_id in unresolved
                    and isinstance(label, str)
                    and label in CLASSIFICATION_LABELS
                ):
                    labels[review_id] = label
                    unresolved.discard(review_id)
            for review_id in sorted(unresolved):
                labels[review_id] = "Other"
            if unresolved:
                warnings.append(
                    f"{len(unresolved)} review(s) were missing or invalid after one "
                    "classification retry and were marked Other."
                )
        if progress_callback and batches:
            progress_callback(
                0.35 * batch_number / len(batches),
                f"Classifying review batch {batch_number} of {len(batches)}...",
            )

    classified = reviews.copy()
    classified["label"] = classified["review_id"].map(labels).fillna("Other")
    return classified, warnings


def discover_clusters(
    classified_reviews: pd.DataFrame, client: groq.Groq
) -> tuple[list[dict[str, str]], list[str]]:
    """Discover up to twelve typed backlog titles from eligible reviews."""
    sample_limit_per_type = DISCOVERY_SAMPLE_SIZE // 2
    bug_sample = classified_reviews[classified_reviews["label"] == "Bug"].head(
        sample_limit_per_type
    )
    feature_sample = classified_reviews[
        classified_reviews["label"] == "Feature Request"
    ].head(sample_limit_per_type)
    eligible = pd.concat([bug_sample, feature_sample]).head(DISCOVERY_SAMPLE_SIZE)
    if eligible.empty:
        return [], []

    sample = [
        {"review_id": row.review_id, "text": row.cleaned_review_text}
        for row in eligible.itertuples(index=False)
    ]
    response = request_json(
        client, "cluster_discover", {"reviews": sample, "max_items": 12}
    )
    records = _get_list(response, "items")
    titles: list[dict[str, str]] = []
    warnings: list[str] = []
    seen_titles: set[str] = set()

    for record in records:
        if not isinstance(record, dict):
            continue
        title = record.get("title")
        item_type = record.get("type")
        if not isinstance(title, str) or not title.strip():
            warnings.append("Ignored a cluster with an empty title.")
            continue
        normalized_type = {
            "Bug": "Bug",
            "Feature": "Feature",
            "Feature Request": "Feature",
        }.get(item_type) if isinstance(item_type, str) else None
        if normalized_type is None:
            warnings.append(f"Ignored cluster '{title}' with an invalid type.")
            continue
        dedupe_key = title.strip().casefold()
        if dedupe_key in seen_titles:
            continue
        if len(titles) == 12:
            warnings.append("Only the first 12 valid cluster titles were kept.")
            break
        titles.append({"title": title.strip(), "type": normalized_type})
        seen_titles.add(dedupe_key)

    if not titles:
        warnings.append(
            "Cluster discovery returned no valid titles; eligible reviews will be Unassigned."
        )
    return titles, warnings


def assign_reviews_to_clusters(
    classified_reviews: pd.DataFrame,
    titles: list[dict[str, str]],
    client: groq.Groq,
    progress_callback: ProgressCallback | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Assign each eligible review to one or more discovered titles."""
    eligible = classified_reviews[
        classified_reviews["label"].isin({"Bug", "Feature Request"})
    ]
    if eligible.empty:
        return pd.DataFrame(columns=["review_id", "title", "type"]), []

    warnings: list[str] = []
    if not titles:
        return (
            pd.DataFrame(
                [
                    {
                        "review_id": row.review_id,
                        "title": "Unassigned",
                        "type": "Bug" if row.label == "Bug" else "Feature",
                    }
                    for row in eligible.itertuples(index=False)
                ],
                columns=["review_id", "title", "type"],
            ),
            warnings,
        )
    title_types = {item["title"]: item["type"] for item in titles}
    output_rows: list[dict[str, str]] = []
    batch_count = math.ceil(len(eligible) / ASSIGNMENT_BATCH_SIZE)

    for batch_start in range(0, len(eligible), ASSIGNMENT_BATCH_SIZE):
        batch = eligible.iloc[batch_start : batch_start + ASSIGNMENT_BATCH_SIZE]
        batch_number = batch_start // ASSIGNMENT_BATCH_SIZE + 1
        requested_ids = set(batch["review_id"])
        response = request_json(
            client,
            "cluster_assign",
            {
                "reviews": [
                    {"review_id": row.review_id, "text": row.cleaned_review_text}
                    for row in batch.itertuples(index=False)
                ],
                "titles": titles,
            },
        )
        records = _get_list(response, "assignments")
        returned: dict[str, list[Any]] = {}
        for record in records:
            if not isinstance(record, dict):
                continue
            review_id = str(record.get("review_id", ""))
            if review_id not in requested_ids:
                warnings.append(
                    f"Assignment batch {batch_number}: ignored unknown review_id."
                )
                continue
            raw_titles = record.get("titles", [])
            if isinstance(raw_titles, str):
                raw_titles = [raw_titles]
            if not isinstance(raw_titles, list):
                warnings.append(
                    f"Assignment batch {batch_number}: invalid titles for {review_id}."
                )
                continue
            returned[review_id] = raw_titles

        for row in batch.itertuples(index=False):
            assigned_titles: set[str] = set()
            for raw_title in returned.get(row.review_id, []):
                if not isinstance(raw_title, str):
                    continue
                if raw_title.strip().casefold() == "unassigned":
                    continue
                if raw_title not in title_types:
                    warnings.append(
                        f"Assignment batch {batch_number}: ignored unknown cluster title."
                    )
                    continue
                assigned_titles.add(raw_title)

            if not assigned_titles:
                item_type = "Bug" if row.label == "Bug" else "Feature"
                output_rows.append(
                    {
                        "review_id": row.review_id,
                        "title": "Unassigned",
                        "type": item_type,
                    }
                )
                if row.review_id not in returned:
                    warnings.append(
                        f"Assignment missing for {row.review_id}; marked Unassigned."
                    )
                continue

            for title in sorted(assigned_titles):
                output_rows.append(
                    {
                        "review_id": row.review_id,
                        "title": title,
                        "type": title_types[title],
                    }
                )

        if batch_count and progress_callback:
            progress = 0.48 + 0.34 * (batch_number / batch_count)
            progress_callback(progress, "Assigning reviews to clusters...")

    assignments = pd.DataFrame(
        output_rows, columns=["review_id", "title", "type"]
    ).drop_duplicates(["review_id", "title", "type"])
    return assignments, warnings


def _story_key(item_type: str, title: str) -> str:
    return f"{item_type}||{title}"


def generate_user_stories(
    backlog: pd.DataFrame,
    assignments: pd.DataFrame,
    reviews: pd.DataFrame,
    client: groq.Groq,
    progress_callback: ProgressCallback | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Generate validated stories for the five highest-ranked backlog items."""
    updated_backlog = backlog.copy()
    updated_backlog["user_story"] = ""
    stories: dict[str, dict[str, Any]] = {}
    review_lookup = reviews.set_index("review_id")

    top_items = updated_backlog[updated_backlog["title"] != "Unassigned"].head(5)
    for story_number, item in enumerate(top_items.itertuples(index=False), start=1):
        item_assignments = assignments[
            (assignments["title"] == item.title)
            & (assignments["type"] == item.type)
        ]
        sample_ids = item_assignments["review_id"].drop_duplicates().head(5)
        samples = [
            {
                "review_id": review_id,
                "text": str(review_lookup.loc[review_id, "cleaned_review_text"]),
            }
            for review_id in sample_ids
        ]
        response = request_json(
            client,
            "user_story",
            {
                "title": item.title,
                "type": item.type,
                "sample_reviews": samples,
            },
        )
        if not isinstance(response, dict):
            raise LLMError("Groq returned an invalid user-story JSON object.")
        story = response.get("story")
        criteria = response.get("acceptance_criteria")
        if not isinstance(story, str) or not re.fullmatch(
            r"As a .+,\s*I want .+\s+so that .+",
            story.strip(),
            flags=re.IGNORECASE,
        ):
            raise LLMError(
                f"Groq returned an invalid story format for '{item.title}'."
            )
        if (
            not isinstance(criteria, list)
            or not 2 <= len(criteria) <= 3
            or not all(isinstance(value, str) and value.strip() for value in criteria)
        ):
            raise LLMError(
                f"Groq returned invalid acceptance criteria for '{item.title}'."
            )

        story_data = {
            "story": story.strip(),
            "acceptance_criteria": [value.strip() for value in criteria],
        }
        stories[_story_key(item.type, item.title)] = story_data
        csv_story = story_data["story"] + "\nAcceptance criteria:\n" + "\n".join(
            f"- {criterion}" for criterion in story_data["acceptance_criteria"]
        )
        row_mask = (
            (updated_backlog["title"] == item.title)
            & (updated_backlog["type"] == item.type)
        )
        updated_backlog.loc[row_mask, "user_story"] = csv_story
        if progress_callback:
            progress_callback(
                0.83 + 0.17 * story_number / max(len(top_items), 1),
                f"Writing user story {story_number} of {len(top_items)}...",
            )

    return updated_backlog, stories


def run_analysis(
    reviews: pd.DataFrame,
    client: groq.Groq,
    progress_callback: ProgressCallback | None = None,
) -> AnalysisResult:
    """Run the full review classification, clustering, and story pipeline."""
    warnings: list[str] = []
    classified, classification_warnings = classify_reviews(
        reviews, client, progress_callback=progress_callback
    )
    warnings.extend(classification_warnings)
    if progress_callback:
        progress_callback(0.35, "Review classification complete.")

    titles, discovery_warnings = discover_clusters(classified, client)
    warnings.extend(discovery_warnings)
    if progress_callback:
        progress_callback(0.47, "Cluster discovery complete.")

    assignments, assignment_warnings = assign_reviews_to_clusters(
        classified, titles, client, progress_callback=progress_callback
    )
    warnings.extend(assignment_warnings)
    if progress_callback:
        progress_callback(0.83, "Building the ranked backlog...")

    backlog = build_backlog(assignments, classified)
    backlog, stories = generate_user_stories(
        backlog, assignments, classified, client, progress_callback
    )
    if progress_callback:
        progress_callback(1.0, "Analysis complete.")
    return AnalysisResult(
        reviews=classified,
        assignments=assignments,
        backlog=backlog,
        stories=stories,
        warnings=warnings,
    )

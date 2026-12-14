"""Pandas-backed backlog aggregation and count consistency checks."""

from __future__ import annotations

import pandas as pd

ITEM_COLUMNS = ["title", "type"]
ASSIGNMENT_COLUMNS = ["review_id", "title", "type"]
REVIEW_COLUMNS = [
    "review_id",
    "app_version",
    "stars",
    "device",
    "cleaned_review_text",
]


def build_backlog(
    assignments: pd.DataFrame, reviews: pd.DataFrame
) -> pd.DataFrame:
    """Aggregate one row per review/item assignment into ranked backlog rows."""
    if assignments.empty:
        return pd.DataFrame(
            columns=[
                "rank",
                "title",
                "type",
                "request_count",
                "avg_stars",
                "version_split",
                "device_split",
                "review_ids",
            ]
        )

    missing_assignment_columns = set(ASSIGNMENT_COLUMNS).difference(
        assignments.columns
    )
    missing_review_columns = set(REVIEW_COLUMNS).difference(reviews.columns)
    if missing_assignment_columns or missing_review_columns:
        raise ValueError("Backlog inputs are missing required columns.")

    unique_assignments = assignments[ASSIGNMENT_COLUMNS].drop_duplicates()
    joined = unique_assignments.merge(
        reviews[REVIEW_COLUMNS],
        on="review_id",
        how="inner",
        validate="many_to_one",
    )
    grouped = joined.groupby(ITEM_COLUMNS, dropna=False, sort=False)
    backlog = grouped.agg(
        request_count=("review_id", "nunique"),
        avg_stars=("stars", "mean"),
    ).reset_index()

    version_counts = (
        joined.groupby(ITEM_COLUMNS + ["app_version"], dropna=False)["review_id"]
        .nunique()
        .rename("count")
        .reset_index()
    )
    device_counts = (
        joined.groupby(ITEM_COLUMNS + ["device"], dropna=False)["review_id"]
        .nunique()
        .rename("count")
        .reset_index()
    )
    version_splits = _format_splits(version_counts, "app_version")
    device_splits = _format_splits(device_counts, "device")
    review_id_lists = grouped["review_id"].agg(
        lambda values: ", ".join(sorted(set(values.astype(str))))
    )

    backlog["version_split"] = [
        version_splits.get((row.title, row.type), "")
        for row in backlog.itertuples(index=False)
    ]
    backlog["device_split"] = [
        device_splits.get((row.title, row.type), "")
        for row in backlog.itertuples(index=False)
    ]
    backlog["review_ids"] = [
        review_id_lists.loc[(row.title, row.type)]
        for row in backlog.itertuples(index=False)
    ]
    backlog = backlog.sort_values(
        ["request_count", "title", "type"],
        ascending=[False, True, True],
        kind="stable",
    ).reset_index(drop=True)
    backlog.insert(0, "rank", range(1, len(backlog) + 1))
    backlog["avg_stars"] = backlog["avg_stars"].round(2)
    assert_counts_match(unique_assignments, backlog)
    return backlog[
        [
            "rank",
            "title",
            "type",
            "request_count",
            "avg_stars",
            "version_split",
            "device_split",
            "review_ids",
        ]
    ]


def _format_splits(counts: pd.DataFrame, field: str) -> dict[tuple[str, str], str]:
    """Format pre-aggregated pandas distinct-review counts."""
    result: dict[tuple[str, str], str] = {}
    ordered = counts.sort_values(
        ITEM_COLUMNS + ["count", field],
        ascending=[True, True, False, True],
        kind="stable",
    )
    for (title, item_type), group in ordered.groupby(ITEM_COLUMNS, sort=False):
        result[(title, item_type)] = ", ".join(
            f"{row[field]}: {int(row['count'])}" for _, row in group.iterrows()
        )
    return result


def assert_counts_match(
    assignments: pd.DataFrame, backlog: pd.DataFrame
) -> None:
    """Ensure every backlog count equals its distinct assigned review IDs."""
    expected = assignments.groupby(ITEM_COLUMNS)["review_id"].nunique().sort_index()
    actual = backlog.set_index(ITEM_COLUMNS)["request_count"].sort_index()
    pd.testing.assert_series_equal(
        actual.astype("int64"),
        expected.astype("int64"),
        check_names=False,
        check_dtype=False,
    )


def filter_backlog_by_type(backlog: pd.DataFrame, item_type: str) -> pd.DataFrame:
    """Filter backlog rows by item type using pandas."""
    if item_type == "All":
        return backlog.copy()
    return backlog[backlog["type"] == item_type].copy()

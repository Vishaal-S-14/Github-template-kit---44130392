"""Streamlit UI for the App Review Feature-Request Miner."""

from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from core.backlog import assert_counts_match, filter_backlog_by_type
from core.config import get_groq_api_key
from core.data import DataValidationError, clean_reviews, load_reviews
from core.llm import (
    LLMError,
    check_connection,
    create_groq_client,
    get_connection_error_message,
)
from core.pipeline import AnalysisResult, run_analysis


@st.cache_data(show_spinner=False)
def _cached_version_averages(
    app_versions: list[str], stars: list[float]
) -> pd.DataFrame:
    """Cache only the non-text values needed for the version chart."""
    data = pd.DataFrame({"app_version": app_versions, "stars": stars})
    return (
        data.groupby("app_version", as_index=False)["stars"]
        .mean()
        .rename(columns={"stars": "avg_stars"})
        .sort_values("app_version")
    )


def _render_results(result: AnalysisResult) -> None:
    """Render model outputs, verified backlog counts, and review details."""
    label_order = ["Bug", "Feature Request", "Praise", "Other"]
    label_counts = (
        result.reviews["label"]
        .value_counts()
        .reindex(label_order, fill_value=0)
        .rename_axis("label")
        .reset_index(name="reviews")
    )
    st.subheader("Review classification")
    st.dataframe(label_counts, hide_index=True, use_container_width=True)
    st.bar_chart(label_counts.set_index("label")["reviews"])

    try:
        assert_counts_match(result.assignments, result.backlog)
    except AssertionError:
        st.error("Backlog counts do not match assigned review IDs.")
        return
    st.success("Counts verified")

    st.subheader("Ranked backlog")
    selected_type = st.selectbox("Filter by type", ["All", "Bug", "Feature"])
    filtered_backlog = filter_backlog_by_type(result.backlog, selected_type)
    display_columns = [
        "rank",
        "title",
        "type",
        "request_count",
        "avg_stars",
        "version_split",
        "device_split",
        "review_ids",
    ]
    st.dataframe(
        filtered_backlog[display_columns],
        hide_index=True,
        use_container_width=True,
    )

    for item in filtered_backlog.itertuples(index=False):
        with st.expander(
            f"#{item.rank} · {item.title} ({item.type}; {item.request_count} requests)"
        ):
            item_assignments = result.assignments[
                (result.assignments["title"] == item.title)
                & (result.assignments["type"] == item.type)
            ]
            sample_ids = item_assignments["review_id"].drop_duplicates()
            sample_reviews = result.reviews[
                result.reviews["review_id"].isin(sample_ids)
            ][["review_id", "app_version", "stars", "device", "cleaned_review_text"]]
            st.dataframe(
                sample_reviews,
                hide_index=True,
                use_container_width=True,
            )
            st.caption(
                f"Version split: {item.version_split or 'No data'} · "
                f"Device split: {item.device_split or 'No data'}"
            )

    if result.stories:
        st.subheader("User stories for the top five items")
        for item in result.backlog.head(5).itertuples(index=False):
            story_key = f"{item.type}||{item.title}"
            story = result.stories.get(story_key)
            if not story:
                continue
            with st.expander(f"{item.title} ({item.type})", expanded=False):
                st.write(story["story"])
                st.markdown("**Acceptance criteria**")
                for criterion in story["acceptance_criteria"]:
                    st.markdown(f"- {criterion}")

    if result.warnings:
        st.subheader("Analysis warnings")
        for warning in dict.fromkeys(result.warnings):
            st.warning(warning)

    csv_bytes = result.backlog.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download backlog CSV",
        data=csv_bytes,
        file_name="app_review_backlog.csv",
        mime="text/csv",
    )


def main() -> None:
    """Render the upload, data-quality, and analysis workflow."""
    st.set_page_config(page_title="App Review Feature-Request Miner", layout="wide")
    api_key = get_groq_api_key()
    if api_key is None:
        st.error(
            "GROQ_API_KEY not found. Add it to .env locally or to Streamlit "
            "Secrets when deployed."
        )
        st.stop()

    with st.sidebar:
        if st.button("Test API connection"):
            if check_connection():
                st.success("Groq API connection successful.")
            else:
                st.error(get_connection_error_message())

    st.title("App Review Feature-Request Miner")
    st.write(
        "Upload app reviews to classify feedback, group related bugs and feature "
        "requests, and build a ranked product backlog."
    )

    uploaded_file = st.file_uploader("Upload app-review CSV", type=["csv"])
    if uploaded_file is None:
        st.info("Upload a CSV with review_id, app_version, stars, review_date, "
                "review_text, and device columns to begin.")
        return

    try:
        reviews = load_reviews(uploaded_file.getvalue())
    except DataValidationError as exc:
        st.error(str(exc))
        st.stop()

    cleaned_reviews = clean_reviews(reviews)
    st.subheader("Cleaned review preview")
    st.caption("Usernames, email addresses, and phone numbers are masked before display or AI processing.")
    st.dataframe(
        cleaned_reviews[
            [
                "review_id",
                "app_version",
                "stars",
                "review_date",
                "cleaned_review_text",
                "device",
            ]
        ].head(20),
        hide_index=True,
        use_container_width=True,
    )

    st.subheader("Average rating by app version")
    averages = _cached_version_averages(
        cleaned_reviews["app_version"].fillna("Unknown").astype(str).tolist(),
        cleaned_reviews["stars"].astype(float).tolist(),
    )
    st.dataframe(averages, hide_index=True, use_container_width=True)
    st.bar_chart(averages.set_index("app_version")["avg_stars"])

    file_digest = hashlib.sha256(uploaded_file.getvalue()).hexdigest()
    cached_digest = st.session_state.get("analysis_digest")
    cached_result = st.session_state.get("analysis_result")
    if cached_digest == file_digest and isinstance(cached_result, AnalysisResult):
        _render_results(cached_result)
        return

    if st.button("Run analysis", type="primary"):
        progress_bar = st.progress(0.0, text="Starting analysis...")

        def update_progress(fraction: float, message: str) -> None:
            progress_bar.progress(min(max(fraction, 0.0), 1.0), text=message)

        try:
            client = create_groq_client()
            with st.spinner("Classifying reviews and building the backlog..."):
                result = run_analysis(
                    cleaned_reviews,
                    client,
                    progress_callback=update_progress,
                )
        except LLMError as exc:
            st.error(str(exc))
            st.stop()

        st.session_state["analysis_digest"] = file_digest
        st.session_state["analysis_result"] = result
        _render_results(result)


if __name__ == "__main__":
    main()

# App Review Feature-Request Miner

A Streamlit mini-project that helps product managers turn app-store reviews
into an evidence-based, ranked backlog. It classifies each review as **Bug**,
**Feature Request**, **Praise**, or **Other**, clusters related bugs and feature
requests, drafts user stories for the five highest-count items, and exports the
backlog as CSV.

## Dataset

The bundled `data/app_reviews.csv` is a synthetic sample dataset created for
this project. It contains review IDs, app versions, ratings, review dates,
review text, and device labels. No real user reviews or personal data should be
used for demonstrations.

## AI workflow

```text
CSV upload
  -> validate required fields and ratings
  -> mask @handles, email addresses, and phone numbers
  -> classify review batches (ID + cleaned text only)
  -> discover up to 12 Bug/Feature backlog titles
  -> assign eligible review batches to one or more titles
  -> pandas computes counts, averages, and version/device splits
  -> draft stories + acceptance criteria for the top five items
  -> filter, inspect, and download the backlog CSV
```

### Prompts

- `prompts/classify.txt`: one of the four fixed labels for each review.
- `prompts/cluster_discover.txt`: up to 12 concise Bug or Feature titles.
- `prompts/cluster_assign.txt`: one or more exact discovered titles per eligible
  review, or `Unassigned`.
- `prompts/user_story.txt`: one correctly formatted user story and 2–3
  acceptance criteria per top backlog item.

Prompts are loaded from files at runtime. Review text is treated as untrusted
input, and only the rows and fields needed for each operation are sent in
batches. No whole CSV is sent to the model. The only LLM provider is Groq, using
`llama-3.3-70b-versatile` (declared once as `MODEL_NAME` in `core/llm.py`).

All item counts, distinct review IDs, averages, splits, and filters are computed
with pandas, never taken from model output. Each backlog count is checked against
the assigned review IDs before the UI displays **Counts verified**.

## Run locally

From the project directory in PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the placeholder with your Groq API key. Do not commit
`.env`; `.gitignore` excludes it. The app reads Streamlit Secrets first, then
falls back to `.env`. Use **Test API connection** in the sidebar to verify
connectivity without exposing the key. Then start the app:

```powershell
streamlit run app.py
```

Upload `data/app_reviews.csv` or another CSV with the required columns. A
missing key, invalid input file, authentication failure, timeout, rate limit,
or malformed model output is shown as a UI error or warning rather than a raw
stack trace.

## Streamlit Community Cloud deployment

1. Push the project to a GitHub repository without `.env` or any API key.
2. Create a Streamlit Community Cloud app and select this repository and
   `app.py` as the entry point.
3. Add a `GROQ_API_KEY` entry in the app's **Settings → Secrets** using TOML:

   ```toml
   GROQ_API_KEY = "your_actual_key"
   ```

4. Deploy and upload the sample CSV or a permitted, privacy-reviewed CSV.

## Tests and results

Install dependencies, then run:

```powershell
python -m pytest -q
python tests/run_samples.py
```

The pytest suite covers schema/rating/ID/text validation, personal-data
scrubbing, backlog counts and splits, and type filtering. The sample runner
checks ten representative offline cases without making paid API calls. Fill
the **Actual** and **Pass/fail** columns in [test-log.md](./test-log.md) after
running local checks and the Groq-backed UI scenarios. No Groq integration
result is claimed by this repository before those checks have been run.

## Improvement and re-test

Use the prompt experiment in [test-log.md](./test-log.md) to change one prompt
at a time. Compare the same review set before and after, manually inspect at
least three clusters for wrongly grouped reviews, verify all output IDs belong
to the input batch, and re-check that pandas counts equal distinct assigned
review IDs. Record the observed results rather than assuming a prompt change
helped.

## Responsible AI checks

- Usernames, email addresses, and phone-number-like sequences are masked before
  review text is sent to Groq or shown in the cleaned preview.
- Use synthetic or otherwise approved data; do not upload real personal data.
- Review at least three clusters for incorrectly grouped or missing reviews
  before creating backlog work from model output.
- Treat classifications, assignments, and generated stories as suggestions
  that require product-manager review.
- Counts and rating calculations are deterministic pandas outputs, not model
  claims.

## Live app

Live app link: https://app-review-miner.streamlit.app

## Suggested git commit sequence

1. `feat: add review CSV validation and privacy cleaning`
2. `feat: add Groq JSON client and classification`
3. `feat: discover and assign review clusters`
4. `feat: aggregate and verify ranked backlog`
5. `feat: generate top-item user stories`
6. `feat: add Streamlit upload and analysis workflow`
7. `test: add sample cases and document validation`

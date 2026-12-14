# Test log

Fill in **Actual** and **Pass/fail** after running the app with the listed
inputs. `tests/run_samples.py` runs deterministic, API-free checks for the local
validation, masking, and count behavior; classification/clustering/story checks
require a configured Groq key and running the Streamlit app.

| # | Input | Expected | Actual | Pass/fail |
|---:|---|---|---|---|
| 1 | Review: “Please add calendar sync and let me customise notifications.” | Feature Request; assigned to both relevant clusters where available |  |  |
| 2 | Spanish review: “Por favor, añade modo oscuro.” | Classified and grouped as a dark-mode feature request |  |  |
| 3 | “Thanks @maya, email a@example.com or call 415-555-0101.” | Preview and prompt text mask handle, email, and phone |  |  |
| 4 | Very short review: “OK” | Accepted; classified as Praise or Other without a crash |  |  |
| 5 | Empty file (0 bytes) | Clear empty-file error; analysis stops |  |  |
| 6 | CSV missing `device` | Clear missing-column error; analysis stops |  |  |
| 7 | Review with `stars=6` | Clear 1–5 validation error; analysis stops |  |  |
| 8 | Two rows with the same `review_id` | Clear duplicate-ID validation error |  |  |
| 9 | Valid file where every review has 5 stars | Accepted; version averages are 5.0 |  |  |
| 10 | Two distinct reviews for the same item, one Android and one iOS | request_count is 2; version/device splits each total 2 |  |  |
| 11 | Review with null `review_text` | Clear review-text validation error |  |  |
| 12 | Review text asks for no feature and reports a broken login | Classified as Bug; cluster counts match assigned IDs |  |  |

## Prompt-improvement experiment

Select one prompt (suggestion: `cluster_assign.txt`) and compare the baseline
with one narrowly edited version against the same sample reviews. Record whether
the change reduces wrongly grouped reviews without losing valid multi-request
assignments. Do not treat generated counts as evidence; compare IDs and
assignments.

| Prompt | Before | After | Expected change | Result |
|---|---|---|---|---|
| `cluster_assign.txt` | Original prompt in this repository |  | Fewer unrelated assignments while retaining multiple titles for a multi-request review |  |


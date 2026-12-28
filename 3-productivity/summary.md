# Summary: AI-55 App Review Feature-Request Miner brief

## Summary
The assignment is to build a Streamlit app that mines app-store reviews for bugs and feature requests and builds a prioritised product backlog. A product manager uploads a CSV of at least 150 reviews (review_id, app_version, stars, review_date, review_text, device). The app uses the Groq API to classify each review as Bug, Feature Request, Praise or Other, cluster similar requests into backlog items with short titles, and write user stories for the top five items. A backlog table ranked by request count, with a version and device split, is shown and can be downloaded as a CSV. The project must be tested, documented in a README, pushed to GitHub and deployed live on Streamlit Community Cloud.

## Five key rules
1. Each backlog item's request count must equal the number of reviews assigned to it, counted in pandas from stored review IDs.
2. All counts, totals, averages and filters are computed with pandas, never by the AI.
3. The Groq API key comes from `st.secrets` or `.env`. A hardcoded or committed key is not allowed.
4. Send only the rows and columns a prompt needs, never the whole CSV.
5. Handle API errors, empty results and invalid AI output with clear messages in the UI.

## Also required
- At least 10 test inputs recorded in `test-log.md`, including a review asking for two features and a review in another language.
- One prompt change, re-tested, with an honest report of whether it helped.
- Usernames removed from review text, 3 clusters checked for wrongly grouped reviews, and no real personal data.

# Generative AI Portfolio

**Name:** Vishaal S

## About
This repository is my Generative AI portfolio. It shows how I learned to write structured prompts, build apps with AI-generated code, test and debug that code, and use AI to save time on everyday work.

## Skills
- **Prompt engineering:** the ROLE / TASK / CONTEXT / INSTRUCTIONS / FORMAT framework, and comparing weak and improved prompts across ChatGPT, Gemini, Claude and Copilot
- **AI-assisted coding:** generating, running, debugging and testing code written with AI
- **Python:** Streamlit, pandas, pypdf, regular expressions and Decimal arithmetic
- **LLM APIs:** the Groq API with the `openai/gpt-oss-20b` model, JSON output, retries and rate-limit handling
- **Testing:** pytest and a written test log
- **Git and GitHub:** commits, `.gitignore`, and keeping API keys out of the code
- **Deployment:** Streamlit Community Cloud, with the API key stored in app Secrets
- **Responsible AI:** removing usernames, using synthetic data only, and computing counts in code instead of trusting the AI

## What is in this repository

| Folder or file | What it contains |
|---|---|
| [`1-prompt-templates`](1-prompt-templates) | Prompt templates with before and after prompts and scores |
| [`2-ai-coding`](2-ai-coding) | Invoice File Extraction app (`file_extraction.py`), `logs.md`, and a bug found and fixed |
| [`3-productivity`](3-productivity) | A summary, an email, a slide outline and my presentation |
| [`4.mini-project/App_reviews_proj`](4.mini-project/App_reviews_proj) | AI-55 App Review Feature-Request Miner |
| [`5-reflection.md`](5-reflection.md) | My reflection on the portfolio |

## Projects

### AI-55 App Review Feature-Request Miner
A Streamlit app that mines app-store reviews for bugs and feature requests. It classifies each review (Bug, Feature Request, Praise or Other), clusters similar requests into backlog items, ranks them by request count with a version and device split, writes user stories for the top 5 items, and lets the user download the backlog as a CSV. All counts are computed with pandas, never by the AI.

- **Built with:** Python, Streamlit, pandas, Groq API, `openai/gpt-oss-20b`
- **Live app:** https://app-review-miner.streamlit.app/
- **Code and README:** [`4.mini-project/App_reviews_proj`](4.mini-project/App_reviews_proj)

### Invoice File Extraction
A Streamlit app that shows 5 AI-generated sample billing invoices one at a time, extracts the data from each, checks the totals, and saves every invoice as a separate section in `logs.md`.

- **Built with:** Python, Streamlit, pypdf, pandas, regular expressions, Decimal arithmetic
- **Code and README:** [`2-ai-coding`](2-ai-coding)

## Run a project locally
```
cd 4.mini-project/App_reviews_proj
pip install -r requirements.txt
streamlit run app.py
```
Add your own `GROQ_API_KEY` in a `.env` file (see `.env.example`). Never commit the key.

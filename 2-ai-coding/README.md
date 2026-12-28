# 2-ai-coding: Invoice File Extraction

## Task
Use AI to write the code for a file extraction app. When it runs in Streamlit it must show 5 sample billing invoices one by one (not a CSV file), extract the data from each invoice, and save every invoice as a separate entry in `logs.md`.

## What I built
`file_extraction.py` is a Streamlit app that:
- shows 5 AI-generated sample invoices, one at a time (invoice 1 of 5, 2 of 5, and so on)
- extracts the invoice number, dates, vendor, customer, currency, line items, subtotal, discount, tax and total
- re-checks the arithmetic in Python, not with the AI:
  - line items add up to the subtotal
  - subtotal - discount + tax equals the total
  - tax matches the stated rate
- saves each invoice as its own section in `logs.md`, and never writes the same invoice twice
- also accepts an uploaded PDF or TXT invoice from the sidebar

**Tech:** Python, Streamlit, pypdf, pandas, regular expressions, Decimal arithmetic.

## Folder structure
```
2-ai-coding
|
|-----file_extraction.py
|
|-----logs.md
|
|-----README.md
```

## How AI was used
- I gave Claude the task and asked for the complete code for a single Streamlit file.
- Claude generated the code and the 5 sample invoices (fictional companies, no real personal data).
- I ran the app, checked the output in `logs.md`, and fixed the problems I found (see below).

## How it works
1. The app reads the invoice text (sample data, or an uploaded PDF or TXT file).
2. Regular expressions pick out each field and the line-item rows.
3. The totals are re-calculated with Decimal arithmetic and compared with the invoice.
4. The result is shown on screen and appended to `logs.md` as a separate section, marked PASS or FAIL for each check.
5. **Next invoice** moves to the following one.

## Run it
```
pip install streamlit pypdf pandas
streamlit run file_extraction.py
```
Click **Extract and save to logs.md**, then **Next invoice**, for all 5 invoices. **Start over** clears `logs.md`.

## Result
All 5 sample invoices were extracted and passed every arithmetic check. `logs.md` has one separate section for each.

| # | Invoice no | Vendor | Total |
|---|---|---|---|
| 1 | INV-2026-1001 | BrightWave Supplies Pvt Ltd | 19,493.60 INR |
| 2 | INV-2026-1002 | Nova Cloud Services | 1,155.53 USD |
| 3 | INV-2026-1003 | GreenLeaf Catering Co | 37,012.50 INR |
| 4 | INV-2026-1004 | Apex Auto Parts Ltd | 83,662.00 INR |
| 5 | INV-2026-1005 | Skyline Printing House | 3,778.50 USD |

[Add screenshot: the app showing one invoice and its extracted data]

[Add screenshot: logs.md with the 5 invoice sections]

## Bug found and fixed
While testing AI-generated code in my AI-55 project, the "Test API connection" button failed with **HTTP 400**.

- **How I found it:** the app showed "Groq connection test failed (HTTP 400)" in the sidebar, even though the API key was correct.
- **Cause:** the code asked the model for JSON output (`response_format={"type": "json_object"}`), but the test message was only `Reply with the word OK.`. JSON mode requires the word "JSON" to appear in the messages.
- **Fix:** I changed the test message so it asks for a JSON object.

Before:
```python
messages=[{"role": "user", "content": "Reply with the word OK."}]
```
After:
```python
messages=[{"role": "user", "content": 'Reply with this JSON object only: {"status": "ok"}'}]
```
- **Re-test:** the connection test succeeded and the analysis ran.

**Other bugs I found and fixed in AI-generated code**
- **HTTP 404:** the model `llama-3.3-70b-versatile` had been retired by Groq. I switched to `openai/gpt-oss-20b` and updated the code, README and tests.
- **NameError:** after an edit, `messages` was not defined in the connection test. I restored the correct message list.
- **Failing test:** a test still expected the old model name and an old token limit. I updated it, and all 17 tests passed.

## What I learned
AI writes working code quickly, but it still has to be run, read and tested. Every bug above was found by running the code and reading the error message.
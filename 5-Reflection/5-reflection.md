# 5. Reflection

## What I worked on
In this portfolio I practised three things: writing better prompts, building apps with AI-generated code, and using AI to save time on everyday tasks. My main project was the AI-55 App Review Feature-Request Miner, a Streamlit app that uses the Groq API to classify app reviews and build a ranked product backlog. I also built an Invoice File Extraction app that reads billing invoices one at a time and saves each one in `logs.md`.

## What I learned

**Prompt engineering.** A prompt with a clear structure (role, task, context, instructions and format) gave much more consistent answers than a one-line request. When I tested the same task on ChatGPT, Gemini, Claude and Copilot, the structured prompt mostly improved the format and consistency of the answers. The labels were already mostly correct with the weak prompt, so the gain was in the output being easy to read and use.

**AI-assisted coding.** AI wrote most of the code quickly, but it did not run perfectly on the first try. I had to run it, read the error messages and fix the problems. The errors I fixed were a retired model (HTTP 404), rate limits (429), a JSON-mode error (HTTP 400), a `NameError` after an edit, and a test that still expected the old model name. After these fixes, all 17 tests passed.

**AI productivity.** AI helped me write documentation, generate sample data, draft an email and a summary, plan a slide outline, and work out Git, GitHub and deployment steps. It saved time, but I still had to read every result and decide what was correct.

## What I learned about using AI responsibly
- The AI should not do the counting. In AI-55, every count and total is calculated with pandas, and in the invoice app the totals are re-checked with Decimal arithmetic.
- API keys belong in Streamlit Secrets or a `.env` file, never in the code or on GitHub.
- Usernames were removed from the reviews before any AI call, and I used only synthetic data, so no real personal data was shared.

## What was difficult
The hardest part was that problems appeared after the app was working, such as the model being retired and the rate limits. I also ran into GitHub's 100-file upload limit because of the virtual environment folder. Fixing these taught me to read error messages carefully and change one thing at a time.

## What I would do differently
- Check which AI models are currently supported before choosing one.
- Run the tests after every AI-generated change, not only at the end.
- Add a `.gitignore` for the virtual environment and cache files at the start of the project.

## Skills I gained
Prompt engineering, Python, Streamlit, the Groq API, pandas, pytest, regular expressions, Git and GitHub, debugging, and deploying an app on Streamlit Community Cloud.

## Next steps
I want to keep using structured prompts, test AI-generated code carefully, and build more small projects that combine AI with data.

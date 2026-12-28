# Slide outline: Generative AI portfolio presentation


1. **Introduction**
   - Title: Generative AI Portfolio
   - Vishaal S,44130392,Sathyabama Institute of Science and Technology,Electronics and Communication Engineering 
   - Scope: prompt engineering, AI-assisted coding and two Streamlit apps

2. **Prompt Engineering**
   - The 5-part framework: ROLE, TASK, CONTEXT, INSTRUCTIONS, FORMAT
   - Prompt 01 (classify app reviews): weak prompt versus improved prompt
   - Tested on ChatGPT, Gemini, Claude and Copilot, scored 1 to 5
   - Screenshots of the weak and strong prompt results

3. **AI-Assisted Coding**
   - Three steps: prompt, generate, verify and fix
   - AI-55: modular code (app.py, core/, prompts/, tests/)
   - Invoice File Extraction: one script, `file_extraction.py`

4. **AI Productivity**
   - 173 synthetic reviews, 5 sample invoices, 4 AI tools compared
   - Documentation, sample data, troubleshooting and deployment help
   - Samples: summary, email and slide outline

5. **Individual Mini-Project**
   - AI-55 App Review Feature-Request Miner
   - Classify, cluster, rank, user stories and CSV download
   - Key rule: counts come from pandas, never from the AI
   - Built with Python, Streamlit, pandas, Groq API and openai/gpt-oss-20b

6. **Project Workflow**
   - AI-55: upload and validate, remove usernames, classify, cluster, count with pandas, ranked backlog
   - Invoice extraction: show invoice, extract with regular expressions, check totals with Decimal, save to logs.md

7. **Testing and Deployment**
   - pytest tests and `test-log.md`
   - Responsible AI checks: usernames removed, counts verified, synthetic data only
   - Deployed on Streamlit Community Cloud, with the API key in Secrets

8. **Challenges and Solutions**
   - Retired model (HTTP 404): switched to openai/gpt-oss-20b
   - Rate limits (429): longer retries, low reasoning effort, token limit
   - JSON-mode error (HTTP 400): the message needed the word JSON
   - NameError after an edit: restored the messages list
   - GitHub file-limit error: left out venv and cache, pushed with Git

9. **Learning Reflection**
   - Structured prompts work better
   - Generated code still needs testing
   - Counting belongs in code
   - APIs change
   - My own reflection

10. **Conclusion**
    - Summary of what I built and learned
    - Live app and GitHub links
    - Next steps and thank you

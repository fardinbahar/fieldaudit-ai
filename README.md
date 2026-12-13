# FieldAudit AI

A Streamlit proof of concept for BroadPeak Investment Group. The demonstration property is Wolf Creek Golf Club, Atlanta, Georgia. Audit observations are fictional and do not establish actual violations. Use anonymous demonstration data only.

## Run locally

Use Python 3.11 and run these commands from the project root on macOS or Linux. In an existing checkout, preserve your current `.env`.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .streamlit/secrets.example.toml .env
```

On Windows, create the environment with `py -3.11 -m venv .venv`, use `.venv\Scripts\python.exe` for subsequent commands, and copy the example only if `.env` does not exist.

Edit the private `.env` file using these names. Keep one setting per line.

| Setting | Purpose |
| --- | --- |
| `APP_PASSWORD` | Required shared access password. Use 16–256 characters and generate a unique random value with a password manager. |
| `GEMINI_API_KEY` | Required for generating and clarifying assessments and analyzing authorized surveys. |
| `GEMINI_MODEL` | Optional. Defaults to `gemini-3.5-flash-lite`. Choose a Gemini model supporting structured JSON output. |
| `GOOGLE_MAPS_API_KEY` | Required for on-demand Places API (New) feedback. Restrict it to that API. |

Start the app and open the local URL printed in the terminal, normally http://localhost:8501. Sign in using the value of `APP_PASSWORD`. Stop the app with Control-C.

```bash
.venv/bin/python -m streamlit run app.py
```

Missing AI or Places keys disable those requests while the remaining tools stay available. Missing or short passwords lock the app. Streamlit Secrets take precedence over `.env` by name, including explicitly blank values. Local Streamlit users may copy `.streamlit/secrets.example.toml` to `.streamlit/secrets.toml` and set values there instead. Restart after changing secrets. See [Streamlit secrets management](https://docs.streamlit.io/develop/concepts/connections/secrets-management).

## Prepare a future GitHub release

Use a private repository and review the complete staging list and diff before committing. Never force-add ignored files. An ignore rule does not remove files from past commits. If a real key enters version history, revoke it and clean the history before sharing.

- Keep real credentials exclusively in local ignored files or the hosting platform's secret manager. The tracked settings template must stay blank except for the public model name.
- Exclude environment folders, SQLite files and sidecars, survey uploads, generated PDFs, local logs, screenshots, database backups and credentials. Check any new filenames, including images and metadata.
- Public demonstration data includes the property address, Place ID, brand assets and example standards. Obtain permission before redistributing brand assets or replacing demo information with internal standards.
- After initializing Git, check the following commands. The first should list every private path given, and the remaining commands should show only intended source, documentation, templates and logo files.

```bash
git check-ignore .env .streamlit/secrets.toml .venv/pyvenv.cfg audits.sqlite3 audits.sqlite3-wal
git status --short --ignored
git diff --cached --name-only
git diff --cached
```

## Streamlit Community Cloud setup

These are instructions for a future deployment. No keys or database files belong in the repository.

1. After reviewing the repository, connect the intended GitHub branch to [Community Cloud](https://share.streamlit.io/). Use `app.py` at the repository root and Python 3.11. Cloud installs the root `requirements.txt`.
2. In **Advanced settings → Secrets**, copy the TOML structure below and fill in real values in the Cloud editor only. Use a separate deployment password and dedicated restricted provider keys. Do not paste the entire local environment file. The experimental Maps Agent key and any former OpenAI keys are unused.
3. Choose private access and limit viewers to authorized demo users. Confirm the password gate appears before any records are visible. Check sign-out, then test with fictional observations. Provider requests may incur charges.
4. Review provider-side quotas and billing alerts before sharing. Protect the Cloud account and repository because anyone able to alter deployed server code could access its secrets.

```toml
APP_PASSWORD = ""
GEMINI_API_KEY = ""
GEMINI_MODEL = "gemini-3.5-flash-lite"
GOOGLE_MAPS_API_KEY = ""
```

See [deployment settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) and [Community Cloud Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Using the application

- **Field visit** collects consultant name, visit date, checklist responses, original observations and optional written photo descriptions. Gemini returns structured results. The app checks category coverage and requires verbatim evidence for findings. Contradictions, missing evidence and ambiguous observations have separate prompts. Answer in the clarification box to preserve the original response. Editing original inputs requires a new review.
- **Dashboard** summarizes supported evidence and priorities, displays severity counts and category risk, and orders actions by deadline. The executive summary uses Gemini-selected quotations and configured actions. Historical charts require two approved demo reports for the property. Same-day approvals count separately. Repeated categories do not prove separate incidents.
- **Approval and audit history** require resolution of all questions, a consultant check and explicit finalization. SQLite stores approved snapshots. Reopen a report to inspect evidence, clarifications, the applicable standard and severity rationale or download a branded PDF. Original reports remain unchanged after edits.
- **Actions** tracks Pending, In Progress and Completed separately. Completion requires notes. A named consultant can verify saved work. Editing it clears verification.
- **Customer feedback** displays Google data separately and supports anonymous first-party survey analysis. Neither source changes audit findings, severity or corrective actions.
- **AI performance** shows session-only Gemini attempts, duration, status, model, available token counts and clarification frequency. It is not a billing statement.

## Access and request limits

The shared password grants access to the entire demo. Sign out on shared devices. Sessions expire after eight hours and are checked again on interaction. Sign-in is limited to 10 submissions per five minutes across the process, including successful attempts. A burst of failed logins can temporarily lock out other users.

Each signed-in browser session can make five Gemini and Places requests combined per rolling minute. Each server process accepts at most 50 Gemini attempts and 20 Places attempts per rolling 24 hours across sessions. Failed outbound attempts count. Blocked attempts make no provider call. Gemini requests cap serialized input at 24,000 characters and output at 1,800 tokens. No automatic retries occur. Limits are defined in `access.py` and `gemini_client.py`.

These are basic safeguards. Restarting or scaling the process resets or separates the counters. Local CLI checks run outside the web login and start their own processes. Set independent provider quotas for spending control. There is no account-level identity verification, role enforcement, tenant isolation, encrypted database or durable rate-limit store.

## Data handling and limitations

**SQLite.** The app creates `audits.sqlite3` on the host. A fresh deployment starts without local reports. [Community Cloud does not guarantee local file persistence](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data). Reports, actions and verifications can disappear after restarts, rebuilds or other instance changes. Download approved PDFs as needed. Use an external persistent database, backups and authenticated access before operational use.

**Gemini.** Assessment requests include checklist answers, rules, notes, written photo evidence and follow-ups. Names and property metadata are omitted unless entered in free text. Avoid confidential data. A matching quotation does not guarantee a correct AI interpretation. Human review is mandatory. Check [Gemini data terms](https://ai.google.dev/gemini-api/terms) before any real usage.

**Google Maps.** Loading feedback requests [Places API (New)](https://developers.google.com/maps/documentation/places/web-service/reference/rest/v1/places) explicitly. The app checks the place name and address. It displays overall rating and count separately from up to five relevance-ranked reviews. Only sampled reviews published in the last three calendar months in the property time zone are shown. Ratings at or below three stars are flagged. Higher ratings may still contain complaints. The [official review summary](https://developers.google.com/maps/documentation/places/web-service/review-summaries) may be unavailable or include older feedback. It is shown only with the required disclosure and source links. No complete review history, date-verified complaint trends or automated Google-to-audit matching are available. The app does not store Google review content in SQLite or pass it to Gemini. Never paste Google content into consultant fields or survey uploads. Review [Maps terms](https://cloud.google.com/maps-platform/terms) and [attribution requirements](https://developers.google.com/maps/documentation/places/web-service/policies) before publishing.

**Direct surveys.** Upload only authorized anonymous first-party CSV files with columns `date,rating,text`. Use YYYY-MM-DD, whole ratings 1–5 and quoted comments. The upload limit is 1 MB. One batch accepts up to 10 distinct recent comments and 10,000 characters. Identical normalized comments count once. Gemini receives the texts, row numbers, ratings and rules after confirmation. Recurrence needs two distinct quoted comments. Possible report overlaps use local category and standard matches and do not confirm a violation.

## Project structure

| Files | Responsibility |
| --- | --- |
| `app.py`, `dashboard.css`, `assets/`, `.streamlit/config.toml` | Navigation, dashboard styling, branding and Streamlit settings |
| `settings.py`, `access.py` | Secret lookup, password gate, session expiration and throttling |
| `property.json`, `standards.py` | One demonstration property, Place ID, time zone, logo, questions, severity rules and deadlines |
| `audit.py`, `prompts.py`, `assessment.py`, `review_ui.py` | Input validation, assessment instructions, evidence checks, clarification and approval |
| `gemini_client.py`, `monitoring.py` | Gemini requests and session measurements |
| `analytics_ui.py`, `actions.py` | Dashboard, trend charts, timelines and follow-up controls |
| `report_store.py`, `reports.py`, `pdf_report.py` | SQLite storage, on-screen reports and in-memory PDFs |
| `places.py`, `feedback_ui.py`, `review_analysis.py` | Google reviews and the independent survey workflow |
| `requirements.txt`, `requirements-test.txt` | Runtime packages and extra test dependencies |
| `test_*.py`, `app_test_utils.py`, `live_check.py` | Offline tests, sign-in test helper and optional live check |

Restart after editing `property.json`. Review the demonstration standards and update the logo and Place ID when changing properties. Dashboard trends match the configured name and address. Audit history is shared across the installation.

## Verification

Run the offline suite from the repository root. It uses temporary databases, fictional responses and mocked network requests.

```bash
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m unittest -v
.venv/bin/python -m pip check
```

Optional live checks can consume quota. Run `.venv/bin/python live_check.py` for a fictional Gemini assessment, `.venv/bin/python places.py` for a Places lookup or `.venv/bin/python review_analysis.py` for fictional sentiment analysis. None is required for deployment or offline tests.

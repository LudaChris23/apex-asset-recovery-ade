# ADE: Autonomous Deal Engine (Deploy-Today Kit)

This is a deployable, low-capital system that:
- Ingests leads from compliant sources (e.g., Craigslist RSS you configure)
- Tracks everything in a local SQLite database
- Runs outreach sequences (SMS/email) if you provide credentials
- Otherwise generates drafts in `app/outbox/` (still deployable today)
- Generates contracts as DOCX from templates (assignable purchase agreement, assignment, contingency)

## What this does NOT do
- It cannot legally create money with no human involvement.
- It cannot provide private “real people contact lists.”
- It does not “skip trace” or scrape restricted platforms.
- It only uses: (a) contact info present on public listings you ingest, and (b) opt-in forms.

## Quick start (Windows / Mac / Linux)
1) Install Python 3.10+
2) Open a terminal in this folder and run:
   - `python -m venv .venv`
   - Activate:
     - Windows: `.venv\Scripts\activate`
     - Mac/Linux: `source .venv/bin/activate`
   - `pip install -r requirements.txt`

3) Copy `.env.example` to `.env` and fill what you want.
   - If you leave Twilio/SMTP empty, ADE will write messages to `app/outbox/`.

4) Edit `lead_sources.yaml` with your real RSS URLs and public surplus sources.

5) Initialize database:
   - `python -m app.ade init`

6) Run one ingestion + outreach cycle:
   - `python -m app.ade ingest`
   - `python -m app.ade outreach`

7) Export to CSV for Google Sheets:
   - `python -m app.ade export`

## Automation (optional)
Run the scheduler (ingest + outreach on a loop):
- `python -m app.ade run`

## Where to look
- Database: `app/data/ade.sqlite`
- Message drafts: `app/outbox/`
- Exports: `app/data/exports/`
- Contracts: `app/data/contracts/`

## Compliance notes (important)
- Only contact people whose info is publicly provided for the specific listing you ingested,
  or who opted in through your form.
- Respect TCPA and local laws for texting/calling. Provide opt-out language in SMS.
- Do not mass-text unknown numbers without consent.

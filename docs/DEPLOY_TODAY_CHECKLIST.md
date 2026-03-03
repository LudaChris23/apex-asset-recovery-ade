# Deploy Today Checklist (No LLC / No Notary)

## 1) Basic setup (15 minutes)
- Create a dedicated Gmail
- Create Google Voice number
- Create a Google Sheet (or use ADE exports)
- Install Python and run ADE locally

## 2) Configure sources (10 minutes)
- Add 2–5 Craigslist RSS URLs to `lead_sources.yaml`
  - Use searches like: as-is, investor special, cash only, fixer, must sell
- Add surplus list URLs you are allowed to use (public county pages/PDFs)

## 3) Run ingestion + outreach
- `python -m app.ade init`
- `python -m app.ade ingest`
- `python -m app.ade outreach`
- Review `app/outbox/` drafts and send manually (or add Twilio/SMTP)

## 4) Convert replies into contracts
- Update lead phone/email in DB or in the exported CSV then re-import (optional)
- Generate a contract:
  - `python -m app.ade contract --lead-id 1 --kind purchase`

## 5) Close the loop
- When you have a deal: export and share the property to buyers.
- Use assignment agreement for your fee.

## Important compliance
- Only contact people whose information is on the listing you ingested or who opted in.
- Include opt-out ("Reply STOP") in SMS.

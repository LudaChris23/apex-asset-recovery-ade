# Opt-in Forms Setup (for compliant outreach)

Use opt-in forms to capture contact info and consent.

## Seller Intake (Google Form)
Title: Cash Offer Request
Fields:
- Name
- Phone (required)
- Email (optional)
- Property Address
- Asking Price
- Condition / Repairs Needed
- Timeline to Sell
- Best time to contact
- Consent checkbox (required): "I agree to be contacted by call/text/email about this request."

Settings:
- Link responses to a Google Sheet
- Export responses as CSV periodically
- Import to ADE:
  python -m app.importer path/to/seller_intake.csv --source "Seller Opt-in" --deal-type Wholesale

## Buyer Intake (Google Form)
Title: Investor Buying Criteria
Fields:
- Name
- Email (required)
- Phone
- Markets / Zip codes
- Max price
- Cash/Hard money (Y/N)
- Proof of funds (optional)
- Consent checkbox

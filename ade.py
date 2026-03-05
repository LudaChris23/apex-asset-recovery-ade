
import os, sys, json, csv, time, hashlib, datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

import requests
import feedparser
import pandas as pd
import phonenumbers
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler

from .sender import send_sms, send_email, sms_available, email_available
from docx import Document
from docx.shared import Pt

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"
OUTBOX_DIR = BASE / "outbox"
EXPORT_DIR = DATA_DIR / "exports"
CONTRACT_DIR = DATA_DIR / "contracts"
DB_PATH = DATA_DIR / "ade.sqlite"

load_dotenv(dotenv_path=Path.cwd()/".env", override=False)

def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")

def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8", errors="ignore")).hexdigest()

def ensure_dirs():
    for d in [DATA_DIR, OUTBOX_DIR, EXPORT_DIR, CONTRACT_DIR]:
        d.mkdir(parents=True, exist_ok=True)

def db():
    import sqlite3
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    ensure_dirs()
    conn = db()
    cur = conn.cursor()
    cur.executescript("""
    PRAGMA journal_mode=WAL;

    CREATE TABLE IF NOT EXISTS leads (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      lead_uid TEXT UNIQUE,
      created_at TEXT,
      source TEXT,
      deal_type TEXT,
      name TEXT,
      phone TEXT,
      email TEXT,
      address TEXT,
      city TEXT,
      state TEXT,
      asking_price TEXT,
      url TEXT,
      status TEXT,
      follow_up_date TEXT,
      notes TEXT
    );

    CREATE TABLE IF NOT EXISTS buyers (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      created_at TEXT,
      name TEXT,
      phone TEXT,
      email TEXT,
      buying_areas TEXT,
      price_range TEXT,
      cash_verified TEXT,
      notes TEXT
    );

    CREATE TABLE IF NOT EXISTS deal_evals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT,
  lead_id INTEGER,
  arv REAL,
  repair REAL,
  mao REAL,
  offer REAL,
  score INTEGER,
  notes TEXT,
  FOREIGN KEY(lead_id) REFERENCES leads(id)
);

CREATE TABLE IF NOT EXISTS messages (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      created_at TEXT,
      lead_id INTEGER,
      channel TEXT,
      direction TEXT,
      template_name TEXT,
      subject TEXT,
      body TEXT,
      sent_at TEXT,
      send_status TEXT,
      FOREIGN KEY(lead_id) REFERENCES leads(id)
    );
    """)
    conn.commit()
    conn.close()

def load_sources(path: Path) -> Dict[str, Any]:
    import yaml
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def normalize_phone(raw: str, default_region="US") -> Optional[str]:
    if not raw:
        return None
    raw = raw.strip()
    try:
        p = phonenumbers.parse(raw, default_region)
        if phonenumbers.is_possible_number(p) and phonenumbers.is_valid_number(p):
            return phonenumbers.format_number(p, phonenumbers.PhoneNumberFormat.E164)
    except Exception:
        return None
    # allow already-e164 even if phonenumbers can't parse (rare)
    if raw.startswith("+") and raw[1:].isdigit():
        return raw
    return None

def upsert_lead(lead: Dict[str, Any]) -> Tuple[bool, Optional[int]]:
    conn = db()
    cur = conn.cursor()
    lead_uid = lead.get("lead_uid") or sha1((lead.get("url","") + "|" + (lead.get("phone") or "") + "|" + (lead.get("address") or "")).strip())
    lead["lead_uid"] = lead_uid
    lead.setdefault("created_at", now_iso())
    lead.setdefault("status", "New")
    cols = ["lead_uid","created_at","source","deal_type","name","phone","email","address","city","state","asking_price","url","status","follow_up_date","notes"]
    values = [lead.get(c) for c in cols]
    try:
        cur.execute(f"INSERT INTO leads ({','.join(cols)}) VALUES ({','.join(['?']*len(cols))})", values)
        conn.commit()
        lid = cur.lastrowid
        conn.close()
        return True, lid
    except Exception:
        conn.close()
        return False, None

def ingest_craigslist_rss(rss_url: str, source_name: str):
    fp = feedparser.parse(rss_url)
    for e in fp.entries:
        url = e.get("link") or ""
        title = e.get("title") or ""
        # Craigslist RSS rarely includes phone/email; we store listing URL and title.
        lead = {
            "source": source_name,
            "deal_type": "Wholesale",
            "name": "",
            "phone": "",
            "email": "",
            "address": title,  # placeholder; user reviews later
            "city": "",
            "state": "",
            "asking_price": "",
            "url": url,
            "notes": f"Title: {title}",
        }
        upsert_lead(lead)

def ingest_surplus_url(url: str, source_name: str):
    # This is a framework: many counties publish PDFs/HTML with tables; formats vary.
    # Here we store the source URL as a lead entry for manual triage.
    lead = {
        "source": source_name,
        "deal_type": "Surplus",
        "name": "",
        "phone": "",
        "email": "",
        "address": "",
        "city": "",
        "state": "",
        "asking_price": "",
        "url": url,
        "notes": "Surplus source ingested. Open URL and extract case/owner info (format varies by county).",
        "status": "Triage",
    }
    upsert_lead(lead)

def ingest():
    ensure_dirs()
    src_path = Path.cwd() / "lead_sources.yaml"
    if not src_path.exists():
        print("Missing lead_sources.yaml in current folder.")
        sys.exit(1)
    # lightweight yaml parsing without dependency? requirements doesn't include pyyaml.
    # We'll parse minimal YAML by asking user to install pyyaml if missing.
    try:
        import yaml  # type: ignore
    except Exception:
        print("PyYAML not installed. Installing now is required for lead_sources.yaml.")
        print("Run: pip install pyyaml")
        sys.exit(1)

    sources = load_sources(src_path)
    for item in sources.get("craigslist_rss", []) or []:
        name = item.get("name","Craigslist RSS")
        url = item.get("url","")
        if url:
            ingest_craigslist_rss(url, name)

    for item in sources.get("surplus_sources", []) or []:
        name = item.get("name","Surplus Source")
        url = item.get("url","")
        if url and "example.gov" not in url:
            ingest_surplus_url(url, name)

    print("Ingestion complete.")

def create_message_draft(lead_id: int, channel: str, subject: str, body: str, template_name: str, send_status: str='draft', sent_at: str|None=None, extra: str|None=None):
    conn = db()
    cur = conn.cursor()
    if extra:
        body = body + f"\n\n[SEND_INFO] {extra}"
    cur.execute(
        "INSERT INTO messages (created_at, lead_id, channel, direction, template_name, subject, body, sent_at, send_status) VALUES (?,?,?,?,?,?,?,?,?)",
        (now_iso(), lead_id, channel, 'out', template_name, subject, body, sent_at, send_status)
    )
    conn.commit()
    conn.close()

def get_sender_profile():
    return {
        "name": os.getenv("SENDER_NAME",""),
        "email": os.getenv("SENDER_EMAIL",""),
        "phone": os.getenv("SENDER_PHONE",""),
    }

def outreach():
    """
    Outreach rules:
    - If SMS/email credentials exist, send.
    - Otherwise, write drafts to outbox and log in DB.
    """
    ensure_dirs()
    sender = get_sender_profile()
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM leads WHERE status IN ('New','Contacted') ORDER BY id ASC LIMIT 50")
    leads = cur.fetchall()
    conn.close()

    for l in leads:
        lead_id = l["id"]
        deal_type = l["deal_type"] or "Wholesale"
        phone = normalize_phone(l["phone"] or "")
        email = (l["email"] or "").strip()

        # Compose based on deal_type
        if deal_type == "Surplus":
            sms = f"Hi. Funds may be owed to you from a foreclosure sale. No upfront cost. If you want help checking, reply YES. Reply STOP to opt out."
            subj = "Possible surplus funds owed to you (no upfront cost)"
            eml = f"Hi,\n\nI’m reaching out because public records sometimes show surplus funds owed after a foreclosure sale. If you want, I can help you check and file on contingency (no recovery = no fee).\n\nReply YES and I’ll send the authorization agreement.\n\n- {sender.get('name','')}\n{sender.get('phone','')}"
        else:
            sms = f"Hi — I saw your property listing. Are you open to a direct as-is offer with a quick close? Reply YES if so. Reply STOP to opt out."
            subj = "Direct as-is offer on your property"
            eml = f"Hi,\n\nI saw your property listing and wanted to ask if you’re open to a direct as-is offer with a quick close.\n\nIf yes, reply with:\n- Asking price\n- Condition (repairs needed)\n- Timeline to sell\n\n- {sender.get('name','')}\n{sender.get('phone','')}"

        # Send or draft
        if phone:
            ok, info = (False,'draft')
            if sms_available():
                ok, info = send_sms(phone, sms)
            st = 'sent' if ok else 'draft'
            create_message_draft(lead_id, 'sms', '', sms, 'sms_v1', send_status=st, sent_at=now_iso() if ok else None, extra=str(info))
            (OUTBOX_DIR / f"sms_lead_{lead_id}.txt").write_text(sms, encoding="utf-8")
        if email:
            ok, info = (False,'draft')
            if email_available():
                ok, info = send_email(email, subj, eml)
            st = 'sent' if ok else 'draft'
            create_message_draft(lead_id, 'email', subj, eml, 'email_v1', send_status=st, sent_at=now_iso() if ok else None, extra=str(info))
            (OUTBOX_DIR / f"email_lead_{lead_id}.txt").write_text(f"SUBJECT: {subj}\n\n{eml}", encoding="utf-8")

    # Update statuses to Contacted if we drafted messages
    conn = db()
    cur = conn.cursor()
    cur.execute("UPDATE leads SET status='Contacted' WHERE status='New'")
    conn.commit()
    conn.close()
    print(f"Outreach drafted for {len(leads)} leads. See app/outbox/")

def export():
    ensure_dirs()
    conn = db()
    leads_df = pd.read_sql_query("SELECT * FROM leads ORDER BY id DESC", conn)
    buyers_df = pd.read_sql_query("SELECT * FROM buyers ORDER BY id DESC", conn)
    msgs_df = pd.read_sql_query("SELECT * FROM messages ORDER BY id DESC", conn)
    conn.close()
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = EXPORT_DIR / ts
    out_dir.mkdir(parents=True, exist_ok=True)
    leads_df.to_csv(out_dir/"leads.csv", index=False)
    buyers_df.to_csv(out_dir/"buyers.csv", index=False)
    msgs_df.to_csv(out_dir/"messages.csv", index=False)
    print(f"Exported CSVs to {out_dir}")

def gen_contract(lead_id: int, kind: str):
    """
    kind: purchase | assignment | contingency
    Generates a DOCX in app/data/contracts/
    """
    ensure_dirs()
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM leads WHERE id=?", (lead_id,))
    lead = cur.fetchone()
    conn.close()
    if not lead:
        print("Lead not found.")
        sys.exit(1)

    sender = get_sender_profile()
    today = datetime.date.today().strftime("%B %d, %Y")

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    if kind == "purchase":
        doc.add_heading("PURCHASE AND SALE AGREEMENT", level=1)
        doc.add_paragraph(f"Date: {today}")
        doc.add_paragraph(f"Seller: __________________________")
        doc.add_paragraph(f"Buyer: {sender.get('name','__________________________')}")
        doc.add_paragraph(f"Property / Listing: {lead['url'] or ''}")
        doc.add_paragraph(f"Property Address (if known): {lead['address'] or ''}")
        doc.add_paragraph("")
        doc.add_paragraph("Purchase Price: $____________")
        doc.add_paragraph("Earnest Money: $100 (refundable if clear title not provided)")
        doc.add_paragraph("Closing Date: On or before ____________")
        doc.add_paragraph("")
        doc.add_paragraph("ASSIGNABILITY: Buyer may assign this Agreement without Seller consent.")
        doc.add_paragraph("AS-IS: Property is sold as-is with no warranties.")
        doc.add_paragraph("TITLE: Seller guarantees clear and marketable title at closing.")
        doc.add_paragraph("")
        doc.add_paragraph("Seller Signature: ______________________   Date: ____________")
        doc.add_paragraph("Buyer Signature: _______________________   Date: ____________")

    elif kind == "assignment":
        doc.add_heading("ASSIGNMENT OF CONTRACT", level=1)
        doc.add_paragraph(f"Date: {today}")
        doc.add_paragraph("Assignor: __________________________")
        doc.add_paragraph("Assignee: __________________________")
        doc.add_paragraph(f"Original Deal / Listing URL: {lead['url'] or ''}")
        doc.add_paragraph("")
        doc.add_paragraph("Assignment Fee: $____________")
        doc.add_paragraph("")
        doc.add_paragraph("Assignee agrees to assume all rights and obligations under the original agreement.")
        doc.add_paragraph("")
        doc.add_paragraph("Assignor Signature: ______________________   Date: ____________")
        doc.add_paragraph("Assignee Signature: ______________________   Date: ____________")

    elif kind == "contingency":
        doc.add_heading("RECOVERY AGREEMENT (SURPLUS FUNDS)", level=1)
        doc.add_paragraph(f"Date: {today}")
        doc.add_paragraph("Client: __________________________")
        doc.add_paragraph(f"Representative: {sender.get('name','__________________________')}")
        doc.add_paragraph("")
        doc.add_paragraph("Related Property / Case (if known): __________________________")
        doc.add_paragraph("")
        doc.add_paragraph("Client appoints Representative to assist with recovering any surplus/excess proceeds.")
        doc.add_paragraph("Fee: 30% of recovered funds. No recovery = no fee.")
        doc.add_paragraph("")
        doc.add_paragraph("Client Signature: ______________________   Date: ____________")
    else:
        print("Unknown kind. Use purchase|assignment|contingency")
        sys.exit(1)

    out = CONTRACT_DIR / f"{kind}_lead_{lead_id}.docx"
    doc.save(out)
    print(f"Contract generated: {out}")

def run_scheduler():
    ensure_dirs()
    scheduler = BlockingScheduler(timezone=os.getenv("ADE_TZ","America/Los_Angeles"))
    scheduler.add_job(ingest, "interval", hours=6, id="ingest_6h", max_instances=1, coalesce=True)
    scheduler.add_job(outreach, "interval", hours=8, id="outreach_8h", max_instances=1, coalesce=True)
    print("Scheduler running. Ctrl+C to stop.")
    scheduler.start()


def calc_offer(arv: float, repair: float, desired_margin: float=0.30, closing_costs: float=0.02) -> float:
    return max(0.0, arv * (1.0 - desired_margin - closing_costs) - repair)

def score_deal(arv: float, repair: float, offer: float) -> int:
    if arv <= 0:
        return 0
    disc = max(0.0, (arv - offer) / arv)
    rep_ratio = min(1.0, repair / arv)
    score = 100 * (0.65*disc + 0.35*(1.0 - rep_ratio))
    return int(max(0, min(100, round(score))))

def save_deal_eval(lead_id: int, arv: float, repair: float, offer: float, mao: float, score: int, notes: str=""):
    conn = db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO deal_evals (created_at, lead_id, arv, repair, mao, offer, score, notes) VALUES (?,?,?,?,?,?,?,?)",
        (now_iso(), lead_id, arv, repair, mao, offer, score, notes)
    )
    conn.commit()
    conn.close()

def buyer_blast(lead_id: int, subject: str|None=None):
    ensure_dirs()
    conn = db()
    cur = conn.cursor()
    lead = cur.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
    buyers = cur.execute("SELECT * FROM buyers WHERE email IS NOT NULL AND email!=''").fetchall()
    conn.close()
    if not lead:
        print("Lead not found.")
        return
    if not buyers:
        print("No buyers in database.")
        return

    subj = subject or f"Off-market deal: {lead['address'] or 'Property'}"
    flyer = f"""Deal Summary
Deal Type: {lead['deal_type']}
Source: {lead['source']}
Address/Notes: {lead['address']}
Asking Price: {lead['asking_price']}
Listing URL: {lead['url']}

Reply to this email for details.
"""

    sent = 0
    drafted = 0
    for b in buyers:
        to_email = (b['email'] or '').strip()
        if not to_email:
            continue
        ok, info = (False,'draft')
        if email_available():
            ok, info = send_email(to_email, subj, flyer)
        st = 'sent' if ok else 'draft'
        create_message_draft(int(lead_id), 'email', subj, flyer, 'buyer_blast', send_status=st, sent_at=now_iso() if ok else None, extra=str(info))
        if ok: sent += 1
        else: drafted += 1
    (OUTBOX_DIR / f"buyer_blast_lead_{lead_id}.txt").write_text(f"SUBJECT: {subj}\n\n{flyer}", encoding="utf-8")
    print(f"Buyer blast complete. sent={sent} drafted={drafted}")

def daily_report():
    ensure_dirs()
    conn = db()
    cur = conn.cursor()
    total_leads = cur.execute("SELECT COUNT(*) c FROM leads").fetchone()["c"]
    msgs = cur.execute("SELECT COUNT(*) c FROM messages WHERE created_at >= datetime('now','-1 day')").fetchone()["c"]
    conn.close()
    ts = datetime.datetime.now().strftime("%Y%m%d")
    path = EXPORT_DIR / f"daily_report_{ts}.md"
    path.write_text(f"# ADE Daily Report ({ts})\n\n- Total leads: {total_leads}\n- Messages last 24h: {msgs}\n", encoding="utf-8")
    print(f"Daily report written: {path}")

def usage():

    print("""
ADE commands:
  python -m app.ade init
  python -m app.ade ingest
  python -m app.ade outreach
  python -m app.ade export
  python -m app.ade contract --lead-id 123 --kind purchase|assignment|contingency
  python -m app.ade run
  python -m app.ade web
  python -m app.ade eval --lead-id 123 --arv 350000 --repair 45000
  python -m app.ade buyerblast --lead-id 123
""".strip())

def main():
    if len(sys.argv) < 2:
        usage()
        sys.exit(0)
    cmd = sys.argv[1].lower()

    if cmd == "init":
        init_db()
        print(f"Initialized DB at {DB_PATH}")
    elif cmd == "ingest":
        ingest()
    elif cmd == "outreach":
        outreach()
    elif cmd == "export":
        export()
    elif cmd == "contract":
        # simple arg parse
        lead_id = None
        kind = None
        for i,a in enumerate(sys.argv):
            if a == "--lead-id" and i+1 < len(sys.argv):
                lead_id = int(sys.argv[i+1])
            if a == "--kind" and i+1 < len(sys.argv):
                kind = sys.argv[i+1]
        if lead_id is None or kind is None:
            print("Missing --lead-id and/or --kind")
            sys.exit(1)
        gen_contract(lead_id, kind)
    
     if cmd == "eval":
        lead_id = None
        arv = None
        repair = None
        margin = 0.30
        closing = 0.02
        for i,a in enumerate(sys.argv):
            if a == "--lead-id" and i+1 < len(sys.argv): lead_id = int(sys.argv[i+1])
            if a == "--arv" and i+1 < len(sys.argv): arv = float(sys.argv[i+1])
            if a == "--repair" and i+1 < len(sys.argv): repair = float(sys.argv[i+1])
            if a == "--margin" and i+1 < len(sys.argv): margin = float(sys.argv[i+1])
            if a == "--closing" and i+1 < len(sys.argv): closing = float(sys.argv[i+1])
        if lead_id is None or arv is None or repair is None:
            print("Missing --lead-id, --arv, --repair")
            sys.exit(1)
    mao = calc_offer(arv, repair, desired_margin=margin, closing_costs=closing)
    offer = mao
    score = score_deal(arv, repair, offer=offer)
    save_deal_eval(lead_id, arv, repair, offer, mao, score, notes=f"margin={margin} closing={closing}")
    print(f"Lead #{lead_id}: MAO/Offer=${mao:,.0f} Score={score}/100")

elif cmd == "buyerblast":
    lead_id = None
    for i,a in enumerate(sys.argv):
        if a == "--lead-id" and i+1 < len(sys.argv): lead_id = int(sys.argv[i+1])
    if lead_id is None:
        print("Missing --lead-id")
        sys.exit(1)
    buyer_blast(lead_id)

elif cmd == "web":
    from .web.server import main as web_main
    web_main()

elif cmd == "run":

        run_scheduler()
    else:
        usage()

if __name__ == "__main__":
    main()

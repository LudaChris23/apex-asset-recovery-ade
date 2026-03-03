from __future__ import annotations
import os
from flask import Flask, request, redirect, url_for, render_template_string, send_file
from pathlib import Path
import sqlite3
from ..ade import DB_PATH, init_db, gen_contract, ingest, outreach, export as export_csv, upsert_lead

TEMPL_BASE = '''<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>ADE Console</title>
  <style>
    body{font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial; margin:20px;}
    table{border-collapse:collapse; width:100%;}
    th,td{border:1px solid #ddd; padding:8px; font-size:14px; vertical-align:top;}
    th{background:#f5f5f5; text-align:left;}
    .row{display:flex; gap:14px; flex-wrap:wrap;}
    .card{border:1px solid #ddd; padding:12px; border-radius:10px; min-width:260px; flex:1;}
    input,select,textarea{width:100%; padding:8px; margin:6px 0; box-sizing:border-box;}
    .btn{display:inline-block; padding:8px 10px; border:1px solid #333; border-radius:8px; text-decoration:none; color:#000; background:#fff;}
    .btn-primary{background:#111;color:#fff;border-color:#111;}
    .muted{color:#666;}
    .small{font-size:12px;}
  </style>
</head>
<body>
  <div class="row">
    <div class="card">
      <div><strong>ADE Console</strong></div>
      <div class="muted small">Local only. Data stored in SQLite.</div>
      <div style="margin-top:10px;">
        <a class="btn" href="{{ url_for('index') }}">Leads</a>
        <a class="btn" href="{{ url_for('buyers') }}">Buyers</a>
        <a class="btn" href="{{ url_for('messages') }}">Messages</a>
        <a class="btn" href="{{ url_for('actions') }}">Actions</a>
      </div>
    </div>
    <div class="card">
      <div><strong>Quick Add Lead</strong></div>
      <form method="post" action="{{ url_for('add_lead') }}">
        <input name="source" placeholder="Source (e.g., Manual, Opt-in, CL)" required />
        <select name="deal_type">
          <option>Wholesale</option>
          <option>Surplus</option>
          <option>JV</option>
        </select>
        <input name="name" placeholder="Name" />
        <input name="phone" placeholder="Phone" />
        <input name="email" placeholder="Email" />
        <input name="address" placeholder="Address / Notes" />
        <input name="url" placeholder="Listing URL" />
        <button class="btn btn-primary" type="submit">Add</button>
      </form>
    </div>
  </div>

  <div style="margin-top:18px;">
    {{ body|safe }}
  </div>
</body>
</html>'''

def db():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

app = Flask(__name__)

@app.get("/privacy")
def privacy():
    return render_template_string(TEMPL_BASE, body="""
      <h2>Privacy Policy</h2>
      <pre style="white-space:pre-wrap;">
Apex Asset Recovery LLC respects your privacy.

Information We Collect:
We collect information you provide through our website contact form, including name, phone number, email address, and property details.

How We Use Information:
We use your information solely to respond to inquiries, provide services, and communicate regarding your request.

SMS Communications:
If you opt in, you may receive conversational text messages regarding your inquiry. Message frequency varies. Message and data rates may apply. Reply STOP to unsubscribe. Reply HELP for assistance.

Data Sharing:
We do not sell or share your personal information with third parties for marketing purposes.

Security:
We take reasonable steps to protect your information.

Contact:
Use the contact details listed on the homepage.
      </pre>
    """)

@app.get("/terms")
def terms():
    return render_template_string(TEMPL_BASE, body="""
      <h2>Terms of Service</h2>
      <pre style="white-space:pre-wrap;">
By using this website, you agree to the terms outlined below.

Apex Asset Recovery LLC provides property acquisition and asset recovery services.

SMS Terms:
By submitting your information, you consent to receive conversational SMS messages regarding your inquiry. Message frequency varies. Message and data rates may apply. Reply STOP to opt out. Reply HELP for assistance.

No Guarantee:
Submission of information does not guarantee service or transaction completion.
      </pre>
    """)


@app.get("/")
def index():
    conn = db()
    leads = conn.execute("SELECT * FROM leads ORDER BY id DESC LIMIT 200").fetchall()
    conn.close()
    body = render_template_string("""
      <h2>Leads</h2>
      <table>
        <tr>
          <th>ID</th><th>Deal</th><th>Status</th><th>Source</th><th>Contact</th><th>Address/URL</th><th>Notes</th><th>Actions</th>
        </tr>
        {% for l in leads %}
        <tr>
          <td>{{ l['id'] }}</td>
          <td>{{ l['deal_type'] }}</td>
          <td>{{ l['status'] }}</td>
          <td>{{ l['source'] }}</td>
          <td>
            <div><strong>{{ l['name'] or '' }}</strong></div>
            <div class="small">{{ l['phone'] or '' }}</div>
            <div class="small">{{ l['email'] or '' }}</div>
          </td>
          <td>
            <div class="small">{{ l['address'] or '' }}</div>
            <div class="small"><a href="{{ l['url'] }}" target="_blank">{{ l['url'] }}</a></div>
          </td>
          <td class="small">{{ l['notes'] or '' }}</td>
          <td class="small">
            <a class="btn" href="{{ url_for('edit_lead', lead_id=l['id']) }}">Edit</a>
            <a class="btn" href="{{ url_for('contract', lead_id=l['id'], kind='purchase') }}">Purchase</a>
            <a class="btn" href="{{ url_for('contract', lead_id=l['id'], kind='assignment') }}">Assign</a>
            <a class="btn" href="{{ url_for('contract', lead_id=l['id'], kind='contingency') }}">Contingency</a>
          </td>
        </tr>
        {% endfor %}
      </table>
    """, leads=leads)
    return render_template_string(TEMPL_BASE, body=body)

@app.post("/add_lead")
def add_lead():
    upsert_lead({
        "source": request.form.get("source","Manual"),
        "deal_type": request.form.get("deal_type","Wholesale"),
        "name": request.form.get("name",""),
        "phone": request.form.get("phone",""),
        "email": request.form.get("email",""),
        "address": request.form.get("address",""),
        "url": request.form.get("url",""),
        "status": "New",
        "notes": "",
    })
    return redirect(url_for("index"))

@app.get("/buyers")
def buyers():
    conn = db()
    rows = conn.execute("SELECT * FROM buyers ORDER BY id DESC LIMIT 500").fetchall()
    conn.close()
    body = render_template_string("""
      <h2>Buyers</h2>
      <form method="post" action="{{ url_for('add_buyer') }}">
        <div class="row">
          <div class="card">
            <input name="name" placeholder="Name" required/>
            <input name="email" placeholder="Email" required/>
            <input name="phone" placeholder="Phone"/>
            <input name="buying_areas" placeholder="Buying areas (city/state/zip)"/>
            <input name="price_range" placeholder="Price range"/>
            <select name="cash_verified"><option>Y</option><option selected>N</option></select>
            <textarea name="notes" placeholder="Notes"></textarea>
            <button class="btn btn-primary" type="submit">Add Buyer</button>
          </div>
        </div>
      </form>
      <table>
        <tr><th>ID</th><th>Name</th><th>Email</th><th>Phone</th><th>Areas</th><th>Range</th><th>Verified</th><th>Notes</th></tr>
        {% for b in rows %}
          <tr>
            <td>{{ b['id'] }}</td><td>{{ b['name'] }}</td><td>{{ b['email'] }}</td><td>{{ b['phone'] }}</td>
            <td class="small">{{ b['buying_areas'] }}</td><td class="small">{{ b['price_range'] }}</td>
            <td>{{ b['cash_verified'] }}</td><td class="small">{{ b['notes'] }}</td>
          </tr>
        {% endfor %}
      </table>
    """, rows=rows)
    return render_template_string(TEMPL_BASE, body=body)

@app.post("/buyers/add")
def add_buyer():
    conn = db()
    conn.execute(
      "INSERT INTO buyers (created_at,name,phone,email,buying_areas,price_range,cash_verified,notes) VALUES (datetime('now'),?,?,?,?,?,?,?)",
      (request.form.get("name",""), request.form.get("phone",""), request.form.get("email",""),
       request.form.get("buying_areas",""), request.form.get("price_range",""), request.form.get("cash_verified","N"), request.form.get("notes",""))
    )
    conn.commit()
    conn.close()
    return redirect(url_for("buyers"))

@app.get("/messages")
def messages():
    conn = db()
    rows = conn.execute(
      "SELECT m.*, l.deal_type, l.source FROM messages m LEFT JOIN leads l ON l.id=m.lead_id ORDER BY m.id DESC LIMIT 300"
    ).fetchall()
    conn.close()
    body = render_template_string("""
      <h2>Messages</h2>
      <table>
        <tr><th>ID</th><th>Lead</th><th>Channel</th><th>Status</th><th>Subject</th><th>Body</th></tr>
        {% for m in rows %}
          <tr>
            <td>{{ m['id'] }}</td>
            <td class="small">#{{ m['lead_id'] }} ({{ m['deal_type'] }})</td>
            <td>{{ m['channel'] }}</td>
            <td>{{ m['send_status'] }}</td>
            <td class="small">{{ m['subject'] or '' }}</td>
            <td class="small"><pre style="white-space:pre-wrap;margin:0;">{{ m['body'] }}</pre></td>
          </tr>
        {% endfor %}
      </table>
    """, rows=rows)
    return render_template_string(TEMPL_BASE, body=body)

@app.get("/actions")
def actions():
    body = render_template_string("""
      <h2>Actions</h2>
      <div class="row">
        <div class="card"><strong>Run ingestion</strong><br/><a class="btn btn-primary" href="{{ url_for('do_ingest') }}">Ingest Now</a></div>
        <div class="card"><strong>Run outreach</strong><br/><a class="btn btn-primary" href="{{ url_for('do_outreach') }}">Outreach Now</a></div>
        <div class="card"><strong>Export CSV</strong><br/><a class="btn btn-primary" href="{{ url_for('do_export') }}">Export Now</a></div>
      </div>
    """)
    return render_template_string(TEMPL_BASE, body=body)

@app.get("/do/ingest")
def do_ingest():
    ingest()
    return redirect(url_for("actions"))

@app.get("/do/outreach")
def do_outreach():
    outreach()
    return redirect(url_for("actions"))

@app.get("/do/export")
def do_export():
    export_csv()
    return redirect(url_for("actions"))

@app.get("/contract/<int:lead_id>/<kind>")
def contract(lead_id: int, kind: str):
    gen_contract(lead_id, kind)
    out = Path(DB_PATH).parent / "contracts" / f"{kind}_lead_{lead_id}.docx"
    if out.exists():
        return send_file(out, as_attachment=True)
    return redirect(url_for("index"))

def main():
    init_db()
    host = os.getenv("FLASK_HOST","127.0.0.1")
    port = int(os.getenv("FLASK_PORT","5000"))
    app.run(host=host, port=port, debug=False)

if __name__ == "__main__":
    main()

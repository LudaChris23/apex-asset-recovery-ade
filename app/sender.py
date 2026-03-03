from __future__ import annotations
import os, smtplib, ssl
from email.message import EmailMessage
from typing import Tuple

def sms_available() -> bool:
    return bool(os.getenv("TWILIO_ACCOUNT_SID") and os.getenv("TWILIO_AUTH_TOKEN") and os.getenv("TWILIO_FROM_NUMBER"))

def email_available() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_USER") and os.getenv("SMTP_PASS") and os.getenv("SMTP_FROM"))

def send_sms(to_e164: str, body: str) -> Tuple[bool, str]:
    if not sms_available():
        return False, "Twilio credentials not set"
    try:
        from twilio.rest import Client  # type: ignore
        client = Client(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
        msg = client.messages.create(from_=os.getenv("TWILIO_FROM_NUMBER"), to=to_e164, body=body)
        return True, str(msg.sid)
    except Exception as e:
        return False, f"SMS send failed: {e}"

def send_email(to_email: str, subject: str, body: str) -> Tuple[bool, str]:
    if not email_available():
        return False, "SMTP credentials not set"
    try:
        msg = EmailMessage()
        msg["From"] = os.getenv("SMTP_FROM")
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        host = os.getenv("SMTP_HOST")
        port = int(os.getenv("SMTP_PORT","587"))
        user = os.getenv("SMTP_USER")
        pw = os.getenv("SMTP_PASS")

        context = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.starttls(context=context)
            server.login(user, pw)
            server.send_message(msg)
        return True, "sent"
    except Exception as e:
        return False, f"Email send failed: {e}"

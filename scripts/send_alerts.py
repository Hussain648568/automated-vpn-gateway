#!/usr/bin/env python3
"""
send_alerts.py
Sends alert.txt and alert_geo_location.txt to the admin via Gmail API.
Triggered automatically by n8n every 7 days.

One-time setup:
  1. Run generate_token_local.py on your LOCAL machine (laptop) to get token.json
  2. Copy token.json and credentials.json into the container:
       docker cp credentials.json n8n:/home/node/credentials.json
       docker cp token.json       n8n:/home/node/token.json
  3. Set TO_EMAIL below to your Gmail address
"""

import base64
import os
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

# ── CONFIG — edit these values ────────────────────────────────────────────────

TO_EMAIL = "your_email@gmail.com"   # ← CHANGE THIS to your Gmail address

SCOPES           = ['https://www.googleapis.com/auth/gmail.send']
CREDENTIALS_FILE = '/home/node/credentials.json'
TOKEN_FILE       = '/home/node/token.json'
SUBJECT          = 'VPN Security Alerts Report'
BODY_TEXT        = (
    'Hello,\n\n'
    'Please find the attached VPN security alert files.\n\n'
    'Files attached:\n'
    '  - alert.txt              : Behavioral anomaly alerts\n'
    '  - alert_geo_location.txt : Geolocation alerts\n\n'
    'Regards,\n'
    'Automated VPN Security Monitor'
)
ATTACH_FILES = [
    '/home/node/alert.txt',
    '/home/node/alert_geo_location.txt',
]

# ─────────────────────────────────────────────────────────────────────────────


def get_gmail_service():
    if not os.path.exists(TOKEN_FILE):
        raise Exception("❌ token.json not found. Run generate_token_local.py on your local machine first.")

    creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if creds.expired and creds.refresh_token:
        print("🔄 Refreshing token...")
        creds.refresh(Request())
        with open(TOKEN_FILE, 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)


def send_email():
    if not TO_EMAIL or TO_EMAIL == "your_email@gmail.com":
        print("❌ TO_EMAIL is not set. Edit send_alerts.py and add your Gmail address.")
        return False

    for path in [CREDENTIALS_FILE, TOKEN_FILE] + ATTACH_FILES:
        if not os.path.exists(path):
            print(f"❌ File not found: {path}")
            return False

    try:
        print("🔐 Authenticating with Gmail API...")
        service = get_gmail_service()

        print("📧 Creating email...")
        message = MIMEMultipart()
        message['to']      = TO_EMAIL
        message['subject'] = SUBJECT
        message.attach(MIMEText(BODY_TEXT, 'plain'))

        for file_path in ATTACH_FILES:
            with open(file_path, 'rb') as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header('Content-Disposition',
                            f'attachment; filename="{os.path.basename(file_path)}"')
            message.attach(part)

        raw    = base64.urlsafe_b64encode(message.as_bytes()).decode()
        print("🚀 Sending email...")
        result = service.users().messages().send(userId='me', body={'raw': raw}).execute()
        print(f"✅ Email sent! Message ID: {result['id']}")
        return True

    except Exception as e:
        print(f"❌ Error: {e}")
        return False


if __name__ == "__main__":
    send_email()

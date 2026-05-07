#!/usr/bin/env python3
"""
geolocation_alert.py
Reads parsed VPN logs (pfsense.jsonl), extracts connection IPs,
queries ipinfo.io for the country, and writes an alert for any
connection from a country NOT in the allowed list.

Requirements (install inside the container venv):
    pip install requests
"""

import json
import re
import time
from collections import defaultdict

# ── CONFIG — edit these values ────────────────────────────────────────────────

# Get your free token at https://ipinfo.io/signup  then paste it below
IPINFO_TOKEN = "your_ipinfo_token_here"   # ← CHANGE THIS

IPINFO_URL = "https://ipinfo.io/{ip}/json?token={token}"
JSONL_FILE = "/home/node/pfsense.jsonl"
ALERT_FILE = "/home/node/alert_geo_location.txt"

# ISO-2 country codes that are ALLOWED to connect — add/remove as needed
ALLOWED_COUNTRIES = {"PK", "US", "GB", "CA", "DE", "JP"}

# Delay between IPinfo API calls in seconds (0 = no delay, fine for free tier)
IPINFO_DELAY = 0

# ─────────────────────────────────────────────────────────────────────────────

IP_PORT_RE = re.compile(r"address '(\d+\.\d+\.\d+\.\d+):\d+'")
USER_RE    = re.compile(r"user '([^']+)'")
ip_cache   = {}


def extract_ip(message):
    m = IP_PORT_RE.search(message)
    return m.group(1) if m else None


def extract_user(message):
    m = USER_RE.search(message)
    return m.group(1) if m else "Unknown"


def query_ipinfo_country(ip):
    """Return 2-letter country code or None if lookup fails."""
    if ip in ip_cache:
        return ip_cache[ip]

    if not IPINFO_TOKEN or IPINFO_TOKEN == "your_ipinfo_token_here":
        print("⚠️  IPINFO_TOKEN is not set. Edit geolocation_alert.py and add your token.")
        ip_cache[ip] = None
        return None

    try:
        import requests
        r = requests.get(IPINFO_URL.format(ip=ip, token=IPINFO_TOKEN), timeout=6)
        if r.status_code == 200:
            country = r.json().get("country")
            country = country.upper() if country else None
            ip_cache[ip] = country
            time.sleep(IPINFO_DELAY)
            return country
        ip_cache[ip] = None
        return None
    except Exception:
        ip_cache[ip] = None
        return None


def main():
    try:
        with open(JSONL_FILE, "r", encoding="utf-8") as f:
            raw_lines = [ln.strip() for ln in f if ln.strip()]
    except FileNotFoundError:
        print(f"❌ {JSONL_FILE} not found.")
        return

    alert_lines        = []
    per_user_countries = defaultdict(set)

    for line in raw_lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        message = entry.get("message", "")
        if " - connected" not in message:
            continue

        ts_str   = entry.get("timestamp", "Unknown time")
        username = extract_user(message)
        ip       = extract_ip(message)
        if not ip:
            continue

        country = query_ipinfo_country(ip)
        if not country:
            continue

        if country not in ALLOWED_COUNTRIES:
            alert_lines.append(
                f"ALERT [{ts_str}]: User {username} login from disallowed country {country} (IP: {ip})")
            per_user_countries[username].add(country)

    with open(ALERT_FILE, "w", encoding="utf-8") as af:
        for line in alert_lines:
            af.write(line + "\n")
        af.write("\n" + "=" * 60 + "\n")
        af.write("SUMMARY:\n")
        af.write(f"- Total alerts: {len(alert_lines)}\n")
        for user in sorted(per_user_countries):
            countries = ", ".join(sorted(per_user_countries[user]))
            af.write(f"- {user}: {countries}\n")

    if alert_lines:
        print(f"🚨 {len(alert_lines)} geolocation alert(s) written to {ALERT_FILE}")
    else:
        print("✅ No disallowed-country alerts.")


if __name__ == "__main__":
    main()

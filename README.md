# Automated VPN Gateway with Dynamic Policy Control

A fully automated VPN security monitoring system built on **pfSense + OpenVPN + Python + n8n**.  
It monitors VPN connections in real time, detects suspicious behavior, and emails security alerts to the administrator automatically — no manual checking required.

---

## What This System Detects

| Anomaly | How It Is Triggered |
|---|---|
| Duplicate connection | Same user connects while a session is already active |
| Auth brute-force | 5+ failed logins from same user within 1 hour |
| Off-hours access | Connection outside 9 AM – 5 PM |
| Known bad IP | Connecting IP is found in `bad_ip_dataset.txt` |
| Rapid IP change | Same user connects from 3+ different IPs within 1 hour |
| Disallowed country | Connection originates from a country not in the allowed list |

Alerts are saved to `alert.txt` and `alert_geo_location.txt` and emailed to the admin every 7 days.

---

## System Architecture

```
Remote User (WAN: 192.168.35.0/24)
        │
        │  OpenVPN tunnel (UDP 1194)
        ▼
pfSense Firewall + VPN Server  (WAN: 192.168.35.2 | LAN: 192.168.1.1)
        │
        │  Syslog stream (UDP 514)
        ▼
LAN Ubuntu Machine  (192.168.1.101)
        ├── rsyslog  ──►  /var/log/pfsense.log
        └── Docker
              └── n8n container  (port 5678)
                    │
                    ├── trim_logs.py          keeps log ≤ 1000 lines
                    ├── parse_logs.py         raw log → pfsense.jsonl
                    ├── anomaly_detector.py   jsonl   → alert.txt
                    ├── geolocation_alert.py  jsonl   → alert_geo_location.txt
                    └── send_alerts.py        emails alerts every 7 days
```

---

## Repository Structure

```
automated-vpn-gateway/
├── Dockerfile
├── docker-compose.yml
├── README.md
├── SETUP_GUIDE.md          ← full step-by-step setup walkthrough
├── scripts/
│   ├── anomaly_detector.py
│   ├── geolocation_alert.py     ← set your IPINFO_TOKEN here
│   ├── parse_logs.py
│   ├── send_alerts.py           ← set your TO_EMAIL here
│   ├── trim_logs.py
│   ├── generate_token_local.py  ← run on your laptop to get Gmail token
│   └── test_gmail_api.py
├── n8n/
│   └── vpn_monitoring_workflow.json
└── data/
    └── bad_ip_dataset.txt
```

---

## Quick Setup

> For full step-by-step instructions including VM setup, pfSense config, syslog, Gmail API, and n8n — read **[SETUP_GUIDE.md](SETUP_GUIDE.md)**.

### 1. Clone the repository
```bash
git clone https://github.com/hussainanees984/automated-vpn-gateway.git
cd automated-vpn-gateway
```

### 2. Set your credentials directly in the scripts

Open `scripts/geolocation_alert.py` and set your IPinfo token:
```python
IPINFO_TOKEN = "your_ipinfo_token_here"   # ← paste your token
```

Open `scripts/send_alerts.py` and set your email:
```python
TO_EMAIL = "your_email@gmail.com"   # ← paste your email
```

Open `docker-compose.yml` and set your n8n login:
```yaml
- N8N_BASIC_AUTH_USER=admin
- N8N_BASIC_AUTH_PASSWORD=your_password_here
```

### 3. Create required directories and files on the host
```bash
sudo mkdir -p /mnt/data/vpnlogs
sudo touch /mnt/data/vpnlogs/pfsense.jsonl
sudo touch /mnt/data/vpnlogs/alert.txt
sudo touch /mnt/data/vpnlogs/alert_geo_location.txt
sudo chmod 666 /mnt/data/vpnlogs/*
sudo cp data/bad_ip_dataset.txt /mnt/data/vpnlogs/
sudo cp scripts/*.py /mnt/data/vpnlogs/
```

### 4. Build and start
```bash
docker-compose up -d --build
```

### 5. Access n8n
Open `http://localhost:5678` — import `n8n/vpn_monitoring_workflow.json` and activate it.

---

## Configuring Allowed Countries

Edit `scripts/geolocation_alert.py`:
```python
ALLOWED_COUNTRIES = {"PK", "US", "GB", "CA", "DE", "JP"}
```
Add or remove [ISO 2-letter country codes](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-2).

## Updating the Bad IP List

Add one IP per line to `data/bad_ip_dataset.txt`, then:
```bash
sudo cp data/bad_ip_dataset.txt /mnt/data/vpnlogs/bad_ip_dataset.txt
```

---

## Limitations

- **Detection only (IDS), not blocking (IPS)** — pfSense Community Edition has no public API, so threats cannot be blocked automatically. The system detects and alerts only.
- Log file is capped at 1000 lines for resource efficiency.

---

## Technologies Used

**pfSense CE · OpenVPN · Ubuntu 22.04 · rsyslog · Python 3 · n8n · Docker · Gmail API · IPinfo API**

# Full Setup Guide

This guide walks through every step from scratch. Follow the sections in order.

---

## Table of Contents

1. [VM Topology](#1-vm-topology)
2. [Setting Up pfSense](#2-setting-up-pfsense)
3. [Configuring OpenVPN on pfSense](#3-configuring-openvpn-on-pfsense)
4. [Connecting the Remote User VM](#4-connecting-the-remote-user-vm)
5. [Setting Up the Syslog Server](#5-setting-up-the-syslog-server)
6. [Setting Up Docker and n8n](#6-setting-up-docker-and-n8n)
7. [Preparing the Python Scripts](#7-preparing-the-python-scripts)
8. [Setting Up the Gmail API](#8-setting-up-the-gmail-api)
9. [Importing the n8n Workflow](#9-importing-the-n8n-workflow)
10. [n8n Workflow Explained Node by Node](#10-n8n-workflow-explained-node-by-node)
11. [Testing the System End-to-End](#11-testing-the-system-end-to-end)
12. [File Path Reference](#12-file-path-reference)

---

## 1. VM Topology

The project requires **3 virtual machines**. All three can run on a single physical PC using VirtualBox or VMware.

```
 ╔══════════════════════════════════════════════════════════════════════════════╗
 ║                         WAN NETWORK  192.168.35.0/24                         ║
 ║                                                                              ║
 ║   ┌─────────────────────────────┐                                            ║
 ║   │      WAN Ubuntu VM          │                                            ║
 ║   │   IP  : 192.168.35.100      │  Role  : Remote VPN Client                 ║
 ║   │   OS  : Ubuntu 22.04        │  Tools : OpenVPN client                    ║
 ║   └──────────────┬──────────────┘                                            ║
 ║                  │                                                           ║
 ║                  │  OpenVPN Tunnel (UDP 1194)  ◄── Encrypted Traffic         ║
 ║                  │                                                           ║
 ║   ┌──────────────▼──────────────┐                                            ║
 ║   │       pfSense Firewall      │  WAN Interface : 192.168.35.2              ║
 ║   │     & OpenVPN Server        │                                            ║
 ╚═══╡                             ╞═══════════════════════════════════════════ ╝
     │                             │  LAN Interface : 192.168.1.1
     └──────────────┬──────────────┘
                    │
 ╔══════════════════╪═══════════════════════════════════════════════════════════╗
 ║                  │              LAN NETWORK  192.168.1.0/24                  ║
 ║                  │                                                           ║
 ║   ┌──────────────▼──────────────┐                                            ║
 ║   │      LAN Ubuntu VM          │                                            ║
 ║   │   IP  : 192.168.1.101       │  Role  : Syslog Server + Automation Hub    ║
 ║   │   OS  : Ubuntu 22.04        │  Tools : rsyslog, Docker, n8n, Python      ║
 ║   └─────────────────────────────┘                                            ║
 ╚══════════════════════════════════════════════════════════════════════════════╝
```

### Data Flow Summary

| Step | From | To | Protocol |
|---|---|---|---|
| 1 | WAN Ubuntu VM | pfSense (port 1194) | OpenVPN / UDP |
| 2 | pfSense | LAN Ubuntu VM (port 514) | Syslog / UDP |
| 3 | LAN Ubuntu VM | n8n Docker container | Volume mount |
| 4 | n8n container | Admin email | Gmail API / HTTPS |

### VirtualBox / VMware Network Adapter Setup

| Virtual Machine | Adapter 1 | Adapter 2 |
|---|---|---|
| pfSense | Host-Only Network **A** → WAN (192.168.35.x) | Host-Only Network **B** → LAN (192.168.1.x) |
| LAN Ubuntu | Host-Only Network **B** → LAN (192.168.1.x) | — |
| WAN Ubuntu | Host-Only Network **A** → WAN (192.168.35.x) | — |

> Create two **separate** Host-Only networks in VirtualBox (File → Host Network Manager) so the LAN and WAN segments are fully isolated from each other.

---

## 2. Setting Up pfSense

1. Download **pfSense CE** from [https://www.pfsense.org/download/](https://www.pfsense.org/download/) — select AMD64, DVD image.
2. Create a VM, attach the ISO, and install. During the console setup:
   - Assign **em0** as WAN → `192.168.35.2/24`
   - Assign **em1** as LAN → `192.168.1.1/24`
3. From the **LAN Ubuntu VM**, open a browser and go to `https://192.168.1.1`
   - Default login: username `admin`, password `pfsense`
4. Complete the setup wizard. Leave most defaults, just set your admin password.

---

## 3. Configuring OpenVPN on pfSense

### Step 3.1 — Create a Certificate Authority

1. Go to **System → Cert. Manager → CAs → Add**
2. Fill in:
   - Descriptive name: `VPN-CA`
   - Method: `Create an internal Certificate Authority`
   - Key type: RSA, 2048 bits
   - Common Name: `VPN-CA`
   - Country, State, City: fill as you like
3. Click **Save**

### Step 3.2 — Create a Server Certificate

1. Go to **System → Cert. Manager → Certificates → Add/Sign**
2. Fill in:
   - Method: `Create an internal Certificate`
   - Descriptive name: `ServerCert`
   - Certificate authority: `VPN-CA`
   - Certificate type: `Server Certificate`
   - Common Name: `192.168.35.2`
3. Click **Save**

### Step 3.3 — Create a User and User Certificate

1. Go to **System → User Manager → Add**
2. Fill in:
   - Username: `Hussain`
   - Password: set a strong password
   - Full name: `Muhammad Hussain`
3. Scroll to **User Certificates → Add**:
   - Method: `Create an internal Certificate`
   - Descriptive name: `user1`
   - Certificate authority: `VPN-CA`
4. Click **Save**

### Step 3.4 — Configure the OpenVPN Server

1. Go to **VPN → OpenVPN → Servers → Add**
2. Set these values (leave everything else at default):

   | Field | Value |
   |---|---|
   | Server mode | Remote Access (SSL/TLS + User Auth) |
   | Protocol | UDP on IPv4 only |
   | Interface | WAN |
   | Local port | 1194 |
   | TLS Configuration |  Use TLS Key, Auto-generate |
   | Peer Certificate Authority | VPN-CA |
   | Server certificate | ServerCert |
   | IPv4 Tunnel Network | `10.10.10.0/24` |
   | IPv4 Local Network | `192.168.1.0/24` |
   | Concurrent connections | 20 |
   | Duplicate Connection |  Leave unchecked |
   | Inter-client communication |  Leave unchecked |

3. Click **Save**

### Step 3.5 — Add Firewall Rules

**Allow VPN traffic on WAN:**
1. **Firewall → Rules → WAN → Add**
   - Action: Pass
   - Protocol: UDP
   - Destination: WAN address
   - Destination port: 1194
   - Description: `Allow OpenVPN`
2. Save and Apply

**Allow VPN clients to reach LAN:**
1. **Firewall → Rules → OpenVPN → Add**
   - Action: Pass
   - Source: any
   - Destination: any
   - Description: `Allow VPN clients to LAN`
2. Save and Apply

### Step 3.6 — Export the Client Config File

1. Install the export package: **System → Package Manager → Available Packages** → search `openvpn-client-export` → Install
2. Go to **VPN → OpenVPN → Client Export**
3. Find your user `Hussain` in the list
4. Click **Inline Configurations → Most Clients** to download the `.ovpn` file
5. Transfer this file to the WAN Ubuntu VM

---

## 4. Connecting the Remote User VM

On the **WAN Ubuntu VM** (`192.168.35.100`):

```bash
# Install OpenVPN
sudo apt update && sudo apt install openvpn -y

# Create a folder for config files
mkdir ~/openvpn

# Copy your .ovpn file here (use scp, shared folder, or USB)
# Example if using scp from a local machine:
# scp your-file.ovpn user@192.168.35.100:~/openvpn/

# Connect to VPN (replace filename with your actual .ovpn filename)
sudo openvpn --config ~/openvpn/pfSense-UDP4-1194-Hussain-config.ovpn
```

When prompted:
- Enter Auth Username: `Hussain`
- Enter Auth Password: the password you set in Step 3.3

When you see **`Initialization Sequence Completed`** — the VPN is active.

**Test the connection:**
```bash
# Before VPN: this should FAIL
ping 192.168.1.101

# After VPN connected: this should SUCCEED
ping 192.168.1.101
ping 192.168.1.1
```

---

## 5. Setting Up the Syslog Server

On the **LAN Ubuntu VM** (`192.168.1.101`):

### Step 5.1 — Install rsyslog

```bash
sudo apt update && sudo apt install rsyslog -y
```

### Step 5.2 — Configure rsyslog to receive UDP logs

```bash
sudo nano /etc/rsyslog.conf
```

Find and **uncomment** these two lines (remove the `#`):
```
module(load="imudp")
input(type="imudp" port="514")
```

At the very bottom of the file, add:
```
# Save pfSense logs to a dedicated file
if $fromhost-ip == '192.168.1.1' then /var/log/pfsense.log
& stop
```

Save (Ctrl+O, Enter, Ctrl+X), then:

```bash
sudo systemctl restart rsyslog

# Create the log file and make it writable by Docker
sudo touch /var/log/pfsense.log
sudo chmod 666 /var/log/pfsense.log
```

### Step 5.3 — Configure pfSense to send logs here

1. In pfSense web UI: **Status → System Logs → Settings**
2. Scroll to **Remote Logging Options**
3. Check **Send log messages to remote syslog server**
4. Set:
   - **Source Address**: Default (any)
   - **IP Protocol**: IPv4
   - **Remote log servers**: `192.168.1.101` (port left blank = default 514)
   - **Remote Syslog Contents**: Check **VPN Events** and **General Authentication Events**
5. Click **Save**

### Step 5.4 — Verify logs are arriving

```bash
tail -f /var/log/pfsense.log
```

On the WAN VM, connect and disconnect the VPN — you should see new lines appear in the log immediately.

---

## 6. Setting Up Docker and n8n

On the **LAN Ubuntu VM**:

### Step 6.1 — Install Docker

```bash
sudo apt update
sudo apt install docker.io docker-compose -y
sudo systemctl enable docker
sudo systemctl start docker

# Allow your user to run Docker without sudo
sudo usermod -aG docker $USER
newgrp docker
```

### Step 6.2 — Clone the repository

```bash
git clone https://github.com/hussainanees984/automated-vpn-gateway.git
cd automated-vpn-gateway
```

### Step 6.3 — Create the shared data directory on the host

This is where all scripts and data files live. Docker mounts this directory into the container.

```bash
sudo mkdir -p /mnt/data/vpnlogs

# Create empty output files that Docker will write into
sudo touch /mnt/data/vpnlogs/pfsense.jsonl
sudo touch /mnt/data/vpnlogs/alert.txt
sudo touch /mnt/data/vpnlogs/alert_geo_location.txt

# Make them writable
sudo chmod 666 /mnt/data/vpnlogs/*

# Copy Python scripts and bad IP list into the shared folder
sudo cp scripts/*.py /mnt/data/vpnlogs/
sudo cp data/bad_ip_dataset.txt /mnt/data/vpnlogs/
```

### Step 6.4 — Set your credentials directly in the scripts

**Edit send_alerts.py:**
```bash
nano /mnt/data/vpnlogs/send_alerts.py
```
Change:
```python
TO_EMAIL = "your_email@gmail.com"   # ← replace with your actual Gmail
```

**Edit geolocation_alert.py:**
```bash
nano /mnt/data/vpnlogs/geolocation_alert.py
```
Change:
```python
IPINFO_TOKEN = "your_ipinfo_token_here"   # ← replace with your token from ipinfo.io
```

**Edit docker-compose.yml:**
```bash
nano docker-compose.yml
```
Change:
```yaml
- N8N_BASIC_AUTH_USER=admin
- N8N_BASIC_AUTH_PASSWORD=your_password_here   # ← set a real password
```

### Step 6.5 — Build and start the container

```bash
docker-compose up -d --build
```

Check it is running:
```bash
docker ps
# You should see a container named "n8n" with status "Up"
```

Access n8n at: `http://192.168.1.101:5678`  
Log in with the username and password you set in `docker-compose.yml`.

### Step 6.6 — Install Python dependencies inside the container

```bash
docker exec -it n8n sh

# Inside the container shell:
python3 -m venv /home/node/venv
source /home/node/venv/bin/activate
pip install requests google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
exit
```

---

## 7. Preparing the Python Scripts

After Step 6.3, all scripts are already at `/mnt/data/vpnlogs/` on the host, which maps to `/home/node/` inside the Docker container.

Your host file structure at `/mnt/data/vpnlogs/` will look exactly like this:

```
/mnt/data/vpnlogs/
├── venv/                      ← Python virtual environment (created in Step 6.6)
├── n8n_logs/                  ← n8n log output
├── pfsense_logs/              ← pfsense.log is mounted here by Docker
├── anomaly_detector.py
├── geolocation_alert.py
├── parse_logs.py
├── send_alerts.py
├── trim_logs.py
├── generate_token_local.py
├── test_gmail_api.py
├── bad_ip_dataset.txt
├── pfsense.jsonl              ← generated by parse_logs.py
├── pfsense(2).log             ← created by n8n Read/Write node
├── alert.txt                  ← generated by anomaly_detector.py
└── alert_geo_location.txt     ← generated by geolocation_alert.py
```

Inside Docker (`/home/node/`) this is exactly the same structure because of the volume mount.

> **Note:** `credentials.json` and `token.json` will also be here after Step 8 — they are NOT uploaded to GitHub.

---

## 8. Setting Up the Gmail API

This is needed so `send_alerts.py` can send emails automatically.  
**This step requires a browser — do it on your laptop/PC, not the Ubuntu VM.**

### Step 8.1 — Create a Google Cloud Project

1. Go to [https://console.cloud.google.com/](https://console.cloud.google.com/)
2. Click the project dropdown at the top → **New Project**
3. Name it `vpn-alerts` → **Create**
4. Make sure `vpn-alerts` is selected in the dropdown

### Step 8.2 — Enable the Gmail API

1. In the search bar at the top, type `Gmail API`
2. Click on **Gmail API** → **Enable**

### Step 8.3 — Configure OAuth Consent Screen

1. Go to **APIs & Services → OAuth consent screen**
2. Choose **External** → **Create**
3. Fill in:
   - App name: `vpn-alerts`
   - User support email: your Gmail
   - Developer contact email: your Gmail
4. Click **Save and Continue** through all steps (no need to add scopes manually)
5. On the last page, click **Back to Dashboard**

### Step 8.4 — Create OAuth 2.0 Credentials

1. Go to **APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client IDs**
2. Application type: **Desktop app**
3. Name: `vpn-alerts-desktop`
4. Click **Create**
5. Click **Download JSON** — save the file as `credentials.json`

### Step 8.5 — Generate token.json on your local machine (laptop)

Copy `credentials.json` and `scripts/generate_token_local.py` into the same folder on your laptop. Then run:

```bash
pip install google-auth-oauthlib
python generate_token_local.py
```

A browser window will open. Sign in with your Gmail account and click **Allow**.  
This creates `token.json` in the same folder.

### Step 8.6 — Copy both files into the Docker container

Transfer `credentials.json` and `token.json` to the LAN Ubuntu VM, then:

```bash
# Copy to host shared folder (both scripts and container can see it)
sudo cp credentials.json /mnt/data/vpnlogs/credentials.json
sudo cp token.json       /mnt/data/vpnlogs/token.json
sudo chmod 666 /mnt/data/vpnlogs/credentials.json /mnt/data/vpnlogs/token.json
```

**Test the Gmail integration:**
```bash
docker exec -it n8n sh
source /home/node/venv/bin/activate
python /home/node/send_alerts.py
exit
```

You should see ` Email sent!` and receive an email at your inbox.

---

## 9. Importing the n8n Workflow

1. Open n8n: `http://192.168.1.101:5678`
2. Log in with your credentials
3. In the left sidebar click **Workflows**
4. Click the **+** button → **Import from file**
5. Select `n8n/vpn_monitoring_workflow.json` from the cloned repo
6. The workflow canvas opens — click the **Inactive** toggle in the top-right to **Activate** it

The workflow now runs automatically. You can also click **Execute Workflow** to run it immediately for testing.

---

## 10. n8n Workflow Explained Node by Node

The imported JSON contains **two separate workflows** running on different schedules.

---

### Workflow 1 — Security Pipeline (every 5 minutes)

```
[Schedule Trigger] ──► [Execute Command1] ──► [Read File] ──► [Write File]
                               │                                     │
                         trim_logs.py                        copies log into
                         keeps log ≤                         pfsense(2).log
                         1000 lines                                  │
                                                                     ▼
                                                           [Execute Command]
                                                            parse_logs.py
                                                            raw → jsonl
                                                                     │
                                                                     ▼
                                                           [Execute Command2]
                                                            anomaly_detector.py
                                                            jsonl → alert.txt
                                                                     │
                                                                     ▼
                                                           [Execute Command3]
                                                            geolocation_alert.py
                                                            jsonl → alert_geo_location.txt
```

**Node-by-node breakdown:**

| Node | Type | What it does |
|---|---|---|
| Schedule Trigger | Scheduler | Fires every 5 minutes |
| Execute Command1 | Run command | `python3 /home/node/trim_logs.py` — trims pfsense.log to last 1000 lines |
| Read/Write Files from Disk | File read | Reads `/home/node/pfsense_logs/pfsense.log` (the live syslog file) |
| Read/Write Files from Disk1 | File write | Writes it to `/home/node/pfsense(2).log` (a copy for parse_logs.py to read safely) |
| Execute Command | Run command | `python3 /home/node/parse_logs.py` — converts raw log to pfsense.jsonl |
| Execute Command2 | Run command | `python3 /home/node/anomaly_detector.py` — detects anomalies, writes alert.txt |
| Execute Command3 | Run command | `source /home/node/venv/bin/activate && python /home/node/geolocation_alert.py` — IP geolocation check |

**Why the Read → Write file step?**  
n8n runs inside Docker. The live `pfsense.log` is on the host, mounted read-write into the container. n8n reads the live file and writes a fresh copy called `pfsense(2).log` before passing it to the Python scripts. This prevents parse_logs.py from reading a file that rsyslog is actively writing to at the same time.

---

### Workflow 2 — Email Report (every 7 days)

```
[Schedule Trigger1] ──► [Execute Command4]
                               │
                  source venv/bin/activate
                  && python send_alerts.py
                  emails alert.txt +
                  alert_geo_location.txt
                  to your TO_EMAIL
```

| Node | Type | What it does |
|---|---|---|
| Schedule Trigger1 | Scheduler | Fires every 7 days |
| Execute Command4 | Run command | Activates venv and runs `send_alerts.py` to email both alert files |

---

### Changing the Schedule

To change how often the pipeline runs:
1. In n8n, open the workflow
2. Click the **Schedule Trigger** node
3. Change **Minutes Between Triggers** to any number

To change how often emails are sent:
1. Click the **Schedule Trigger1** node
2. Change `daysInterval` to your preferred value (e.g. `1` for daily)

---

## 11. Testing the System End-to-End

### Test 1 — Verify logs are flowing
```bash
tail -f /var/log/pfsense.log
# On WAN VM: connect/disconnect VPN → log lines should appear instantly
```

### Test 2 — Run the full pipeline manually
```bash
docker exec -it n8n sh
python3 /home/node/trim_logs.py
python3 /home/node/parse_logs.py
python3 /home/node/anomaly_detector.py
cat /home/node/alert.txt
exit
```

### Test 3 — Trigger an off-hours alert
Connect to the VPN outside 9 AM – 5 PM. Run the scripts — `alert.txt` should contain:
```
ALERT [Nov 22 19:34:50]: User Hussain connected outside office hours
```

### Test 4 — Trigger a bad IP alert
Add the WAN VM's IP to the bad IP list:
```bash
echo "192.168.35.100" | sudo tee -a /mnt/data/vpnlogs/bad_ip_dataset.txt
```
Connect via VPN, run the scripts — you should see:
```
CRITICAL [timestamp]: User Hussain connected from known bad IP: 192.168.35.100
```
Remove the test IP when done.

### Test 5 — Trigger a duplicate connection alert
Connect to VPN, then without disconnecting, try to connect again from the same or another machine using the same user certificate. The log will generate a `MULTI:` message which anomaly_detector.py catches.

### Test 6 — Send a test email
```bash
docker exec -it n8n sh
source /home/node/venv/bin/activate
python /home/node/send_alerts.py
exit
```
Check your inbox — you should receive `alert.txt` and `alert_geo_location.txt` as attachments.

---

## 12. File Path Reference

Every hardcoded path in the project and where to change it if your setup differs:

| Script | Variable | Path | Change at |
|---|---|---|---|
| `trim_logs.py` | `LOG_FILE` | `/home/node/pfsense_logs/pfsense.log` | Line 1 |
| `parse_logs.py` | `LOG_FILE` | `/home/node/pfsense(2).log` | Line 4 |
| `parse_logs.py` | `OUTPUT_FILE` | `/home/node/pfsense.jsonl` | Line 5 |
| `anomaly_detector.py` | `JSONL_FILE` | `/home/node/pfsense.jsonl` | Line 18 |
| `anomaly_detector.py` | `ALERT_FILE` | `/home/node/alert.txt` | Line 19 |
| `anomaly_detector.py` | `BAD_IP_FILE` | `/home/node/bad_ip_dataset.txt` | Line 20 |
| `geolocation_alert.py` | `IPINFO_TOKEN` | `"your_ipinfo_token_here"` | Line 18 |
| `geolocation_alert.py` | `JSONL_FILE` | `/home/node/pfsense.jsonl` | Line 22 |
| `geolocation_alert.py` | `ALERT_FILE` | `/home/node/alert_geo_location.txt` | Line 23 |
| `geolocation_alert.py` | `ALLOWED_COUNTRIES` | `{"PK","US","GB",...}` | Line 26 |
| `send_alerts.py` | `TO_EMAIL` | `"your_email@gmail.com"` | Line 20 |
| `send_alerts.py` | `CREDENTIALS_FILE` | `/home/node/credentials.json` | Line 22 |
| `send_alerts.py` | `TOKEN_FILE` | `/home/node/token.json` | Line 23 |
| `docker-compose.yml` | volume | `/var/log/pfsense.log` | Under `volumes:` |
| `docker-compose.yml` | volume | `/mnt/data/vpnlogs` | Under `volumes:` |
| n8n Read node | file path | `/home/node/pfsense_logs/pfsense.log` | Edit node in n8n UI |
| n8n Write node | file path | `/home/node/pfsense(2).log` | Edit node in n8n UI |

> **Do NOT upload `credentials.json` or `token.json` to GitHub.** They give access to your Gmail account.

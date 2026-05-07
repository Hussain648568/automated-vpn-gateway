import re
import json
from collections import deque

LOG_FILE = "/home/node/pfsense(2).log"
OUTPUT_FILE = "/home/node/pfsense.jsonl"
MAX_LOGS = 1000  # maximum number of logs to keep

# Regex for OpenVPN log lines
LOG_PATTERN = re.compile(
    r'^(?P<timestamp>\w+\s+\d+\s+\d+:\d+:\d+)\s+'
    r'(?P<hostname>[\w\.-]+)\s+'
    r'(?P<process>[^\[]+)\[(?P<pid>\d+)\]:\s+'
    r'(?P<message>.*)$'
)

# Extract username and IP when present
SESSION_PATTERN = re.compile(r"(?P<user>[\w\.-]+)/(?P<ip>\d+\.\d+\.\d+\.\d+):?\d*")

# Load existing logs into deque
log_queue = deque(maxlen=MAX_LOGS)
try:
    with open(OUTPUT_FILE, "r") as outfile:
        for line in outfile:
            log_queue.append(line.strip())
except FileNotFoundError:
    pass  # if file doesn't exist yet, start fresh

with open(LOG_FILE, "r") as infile:
    for line in infile:
        line = line.strip()
        match = LOG_PATTERN.match(line)
        if not match:
            continue
        
        data = match.groupdict()

        # Skip logs containing 'MANAGEMENT' (case-insensitive)
        if "MANAGEMENT" in data["message"].upper():
            continue

        # Try to extract user/IP if present
        session = SESSION_PATTERN.search(data["message"])
        if session:
            data.update(session.groupdict())
        else:
            data["user"] = None
            data["ip"] = None
        
        # Add new log to queue; deque will automatically remove oldest if length exceeds MAX_LOGS
        log_queue.append(json.dumps(data))

# Write the updated logs back to file
with open(OUTPUT_FILE, "w") as outfile:
    outfile.write("\n".join(log_queue) + "\n")

print(f"Filtered JSON logs saved to {OUTPUT_FILE} (max {MAX_LOGS} logs)")


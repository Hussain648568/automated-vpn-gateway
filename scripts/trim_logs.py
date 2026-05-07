LOG_FILE = "/home/node/pfsense_logs/pfsense.log"
MAX_LOGS = 1000

# Read all lines from the log file
with open(LOG_FILE, "r") as f:
    lines = f.readlines()

# If more than MAX_LOGS, remove the earliest logs
if len(lines) > MAX_LOGS:
    # Keep only the last MAX_LOGS lines
    lines = lines[-MAX_LOGS:]

# Write back to the same file
with open(LOG_FILE, "w") as f:
    f.writelines(lines)

print(f"Trimmed log file to the last {MAX_LOGS} logs (earliest logs deleted).")


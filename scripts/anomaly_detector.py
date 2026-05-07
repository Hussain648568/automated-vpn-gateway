#!/usr/bin/env python3
"""
Enhanced VPN Security Alert Script
- Detects duplicate connection attempts
- Checks for connections from known bad IPs
- Tracks authentication failures (10 messages = 5 failures) within 1-hour windows
- Detects connections outside office hours (9 AM - 5 PM)
- Adds critical alerts for excessive attempts and bad IPs
- Simple alerts for authentication failures and off-hours connections
- Supports JSONL format (one JSON object per line)
- NEW: Detects rapid IP changes for the same user within 1 hour
"""

import json
import re
from collections import defaultdict
from datetime import datetime, timedelta

def load_bad_ips(bad_ip_file="/data/logs/bad_ip_dataset.txt"):
    """
    Load bad IPs from the dataset file
    """
    bad_ips = set()
    try:
        with open(bad_ip_file, 'r') as f:
            for line in f:
                ip = line.strip()
                if ip and not ip.startswith('#'):  # Skip empty lines and comments
                    bad_ips.add(ip)
        print(f"✅ Loaded {len(bad_ips)} bad IPs from {bad_ip_file}")
        return bad_ips
    except FileNotFoundError:
        print(f"⚠️  Warning: Bad IP file '{bad_ip_file}' not found. Continuing without IP checks.")
        return set()
    except Exception as e:
        print(f"⚠️  Warning: Could not load bad IPs: {e}. Continuing without IP checks.")
        return set()

def extract_ip_from_message(message):
    """
    Extract IP address from connection message
    """
    # Pattern to match IP:port in connection messages
    ip_pattern = r"address '(\d+\.\d+\.\d+\.\d+):\d+'"
    match = re.search(ip_pattern, message)
    if match:
        return match.group(1)
    return None

def extract_username_from_connection(message):
    """
    Extract username from connection message
    """
    # Pattern to match "user 'Hussain' address"
    user_pattern = r"user '([^']+)' address"
    match = re.search(user_pattern, message)
    if match:
        return match.group(1)
    return None

def extract_username_from_auth_failure(message):
    """
    Extract username from authentication failure message
    """
    # Pattern to match "user 'Hussain' could not authenticate"
    user_pattern = r"user '([^']+)' could not authenticate"
    match = re.search(user_pattern, message)
    if match:
        return match.group(1)
    return None

def parse_timestamp(timestamp_str):
    """
    Parse timestamp string to datetime object
    Format: "Nov 23 14:25:20"
    """
    try:
        # Add current year to the timestamp
        current_year = datetime.now().year
        full_timestamp = f"{current_year} {timestamp_str}"
        return datetime.strptime(full_timestamp, "%Y %b %d %H:%M:%S")
    except Exception as e:
        print(f"⚠️  Warning: Could not parse timestamp '{timestamp_str}': {e}")
        return None

def is_within_office_hours(timestamp):
    """
    Check if timestamp is within office hours (9 AM - 5 PM)
    Returns True if within office hours, False if outside
    """
    if not timestamp:
        return True  # Default to True if we can't parse timestamp
    
    hour = timestamp.hour
    # Office hours: 9 AM (9) to 5 PM (17)
    return 9 <= hour < 17

def is_within_time_window(timestamp1, timestamp2, hours=1):
    """
    Check if two timestamps are within the specified hour window
    """
    if not timestamp1 or not timestamp2:
        return False
    time_diff = abs(timestamp1 - timestamp2)
    return time_diff <= timedelta(hours=hours)

def read_jsonl_file(jsonl_file):
    """
    Read JSONL file and return list of log entries
    """
    logs = []
    try:
        with open(jsonl_file, 'r') as f:
            for line_number, line in enumerate(f, 1):
                line = line.strip()
                if line:  # Skip empty lines
                    try:
                        log_entry = json.loads(line)
                        logs.append(log_entry)
                    except json.JSONDecodeError as e:
                        print(f"⚠️  Warning: Invalid JSON on line {line_number}: {e}")
                        continue
        print(f"✅ Loaded {len(logs)} log entries from {jsonl_file}")
        return logs
    except Exception as e:
        print(f"❌ Error reading {jsonl_file}: {e}")
        return []

def check_rapid_ip_changes(user_connection_history, username, current_ip, current_timestamp, max_ip_changes=3, time_window_hours=1):
    """
    Check if a user has connected from too many different IPs within a time window
    Returns True and alert message if rapid IP changes detected, False otherwise
    """
    if username not in user_connection_history:
        return False, None
    
    connections = user_connection_history[username]
    
    # Filter connections within the time window
    recent_connections = [
        (ts, ip) for ts, ip in connections 
        if is_within_time_window(current_timestamp, ts, time_window_hours)
    ]
    
    # Add current connection to recent connections for analysis
    recent_connections.append((current_timestamp, current_ip))
    
    # Get unique IPs from recent connections
    unique_ips = set(ip for _, ip in recent_connections)
    
    # Check if we have more than the threshold of unique IPs
    if len(unique_ips) >= max_ip_changes:
        # Create alert message
        ip_list = ", ".join(sorted(unique_ips))
        alert_msg = (f"CRITICAL: User {username} connected from {len(unique_ips)} "
                    f"different IPs within {time_window_hours} hour: {ip_list}")
        return True, alert_msg
    
    return False, None

def check_vpn_security(jsonl_file="/data/logs/pfsense.jsonl", alert_file="/data/logs/alert.txt", bad_ip_file="/data/logs/bad_ip_dataset.txt"):
    """
    Check for security issues in VPN logs:
    - Duplicate connection attempts
    - Connections from known bad IPs
    - Authentication failures (10 messages = 5 failures) within 1-hour windows
    - Connections outside office hours (9 AM - 5 PM)
    - Rapid IP changes for same user within 1 hour (NEW)
    """
    try:
        # Load bad IPs
        bad_ips = load_bad_ips(bad_ip_file)
        
        # Read the JSONL file
        logs = read_jsonl_file(jsonl_file)
        if not logs:
            print("❌ No log entries found or error reading file.")
            return 0, 0, 0, 0, 0, 0
        
        # Track alerts and counters
        user_duplicate_count = defaultdict(int)
        user_auth_failures = defaultdict(list)  # Store timestamps of auth failures
        user_connection_history = defaultdict(list)  # Store (timestamp, ip) for each user (NEW)
        alerts = []
        critical_alerts = []
        bad_ip_alerts = []
        auth_failure_alerts = []
        off_hours_alerts = []
        rapid_ip_change_alerts = []  # NEW: Track rapid IP change alerts
        processed_auth_windows = set()  # Track already alerted time windows
        processed_ip_change_windows = set()  # NEW: Track already alerted IP change windows
        
        for log_entry in logs:
            message = log_entry.get('message', '')
            timestamp_str = log_entry.get('timestamp', 'Unknown time')
            timestamp = parse_timestamp(timestamp_str)
            
            # 1. Check for duplicate connection warnings
            if "will cause previous active sessions by this client to be dropped" in message:
                # Extract username from the message
                if "client '" in message and "' will cause" in message:
                    start = message.find("client '") + 8
                    end = message.find("'", start)
                    username = message[start:end] if start != -1 and end != -1 else "Unknown"
                else:
                    username = "Unknown"
                
                # Count duplicate attempts for this user
                user_duplicate_count[username] += 1
                
                alert_message = f"ALERT [{timestamp_str}]: Multiple connection request from client {username}"
                alerts.append(alert_message)
                print(f"⚠️  Alert: {alert_message}")
            
            # 2. Check for connections from bad IPs and track user connections
            if " - connected" in message:
                ip = extract_ip_from_message(message)
                username = extract_username_from_connection(message)
                
                if ip and username and timestamp:
                    # NEW: Track user connection for IP change detection
                    user_connection_history[username].append((timestamp, ip))
                    
                    # Clean old connections (older than 2 hours to keep memory usage reasonable)
                    cutoff_time = timestamp - timedelta(hours=2)
                    user_connection_history[username] = [
                        (ts, ip_addr) for ts, ip_addr in user_connection_history[username]
                        if ts >= cutoff_time
                    ]
                    
                    # NEW: Check for rapid IP changes
                    rapid_ip_detected, ip_alert_msg = check_rapid_ip_changes(
                        user_connection_history, username, ip, timestamp,
                        max_ip_changes=3, time_window_hours=1
                    )
                    
                    if rapid_ip_detected and ip_alert_msg:
                        # Create unique identifier for this alert to avoid duplicates
                        alert_id = f"{username}_{timestamp.strftime('%Y%m%d%H')}"
                        if alert_id not in processed_ip_change_windows:
                            full_alert_msg = f"CRITICAL [{timestamp_str}]: {ip_alert_msg}"
                            rapid_ip_change_alerts.append(full_alert_msg)
                            processed_ip_change_windows.add(alert_id)
                            print(f"🚨 {full_alert_msg}")
                
                if ip and ip in bad_ips:
                    bad_ip_message = f"CRITICAL [{timestamp_str}]: User {username} connected from known bad IP: {ip}"
                    bad_ip_alerts.append(bad_ip_message)
                    print(f"🚨 {bad_ip_message}")
                
                # Check for connections outside office hours
                if username and timestamp:
                    if not is_within_office_hours(timestamp):
                        off_hours_message = f"ALERT [{timestamp_str}]: User {username} connected outside office hours"
                        off_hours_alerts.append(off_hours_message)
                        print(f"🌙 {off_hours_message}")
            
            # 3. Check for authentication failures with time window tracking
            if "could not authenticate" in message:
                username = extract_username_from_auth_failure(message)
                if username and timestamp:
                    # Add this failure to user's history
                    user_auth_failures[username].append(timestamp)
                    
                    # Sort timestamps to maintain chronological order
                    user_auth_failures[username].sort()
                    
                    # Check for 10 messages (5 authentication failures) within 1-hour windows
                    failures = user_auth_failures[username]
                    
                    # Look for windows with 10 or more failures
                    for i in range(len(failures)):
                        window_start = failures[i]
                        window_end = window_start + timedelta(hours=1)
                        
                        # Count failures in this 1-hour window
                        failures_in_window = [t for t in failures if window_start <= t <= window_end]
                        
                        if len(failures_in_window) >= 10:
                            # Create a unique identifier for this window to avoid duplicate alerts
                            window_id = f"{username}_{window_start.strftime('%Y%m%d%H')}"
                            
                            if window_id not in processed_auth_windows:
                                actual_failures = len(failures_in_window) // 2  # 2 messages per actual failure
                                auth_fail_message = f"ALERT [{timestamp_str}]: User {username} has {actual_failures} authentication fails in an hour (window: {window_start.strftime('%H:%M')} - {window_end.strftime('%H:%M')})"
                                auth_failure_alerts.append(auth_fail_message)
                                processed_auth_windows.add(window_id)
                                print(f"🔐 {auth_fail_message}")
                                
                                # Remove processed failures from the list to avoid reprocessing
                                # Keep only failures outside this window for future checks
                                user_auth_failures[username] = [t for t in failures if t > window_end]
                                break
        
        # 4. Check for users with more than 5 duplicate attempts
        for username, count in user_duplicate_count.items():
            if count > 5:
                critical_message = f"CRITICAL: {count} time multiple connection request from user {username}"
                critical_alerts.append(critical_message)
                print(f"🚨 {critical_message}")
        
        # Calculate total critical messages (including rapid IP changes)
        total_critical_messages = len(bad_ip_alerts) + len(critical_alerts) + len(rapid_ip_change_alerts)
        
        # Write all alerts to file
        with open(alert_file, 'w') as f:
            # Write regular alerts (duplicate connections)
            for alert in alerts:
                f.write(alert + "\n")
            
            # Write authentication failure alerts (as simple alerts)
            for auth_alert in auth_failure_alerts:
                f.write(auth_alert + "\n")
            
            # Write off-hours connection alerts
            for off_hours_alert in off_hours_alerts:
                f.write(off_hours_alert + "\n")
            
            # Write bad IP alerts
            for bad_ip_alert in bad_ip_alerts:
                f.write(bad_ip_alert + "\n")
            
            # Write rapid IP change alerts (NEW)
            for rapid_ip_alert in rapid_ip_change_alerts:
                f.write(rapid_ip_alert + "\n")
            
            # Write critical alerts (excessive duplicates)
            for critical_alert in critical_alerts:
                f.write(critical_alert + "\n")
            
            # Add summary if we have any alerts
            total_written = (len(alerts) + len(auth_failure_alerts) + len(off_hours_alerts) + 
                           len(bad_ip_alerts) + len(rapid_ip_change_alerts) + len(critical_alerts))
            if total_written > 0:
                f.write("\n" + "="*60 + "\n")
                f.write(f"SUMMARY:\n")
                f.write(f"- Duplicate connection alerts: {len(alerts)}\n")
                f.write(f"- Authentication failure alerts: {len(auth_failure_alerts)}\n")
                f.write(f"- Off-hours connection alerts: {len(off_hours_alerts)}\n")
                f.write(f"- Bad IP alerts: {len(bad_ip_alerts)}\n")
                f.write(f"- Rapid IP change alerts: {len(rapid_ip_change_alerts)}\n")  # NEW
                f.write(f"- Critical duplicate alerts: {len(critical_alerts)}\n")
                f.write(f"- Total critical messages: {total_critical_messages}\n")
        
        # Print summary
        total_alerts = len(alerts)
        total_auth_fail = len(auth_failure_alerts)
        total_off_hours = len(off_hours_alerts)
        total_bad_ip = len(bad_ip_alerts)
        total_rapid_ip = len(rapid_ip_change_alerts)  # NEW
        total_critical = len(critical_alerts)
        
        if (total_alerts > 0 or total_auth_fail > 0 or total_off_hours > 0 or 
            total_bad_ip > 0 or total_rapid_ip > 0 or total_critical > 0):
            print(f"\n✅ {total_alerts} duplicate alert(s), {total_auth_fail} auth failure alert(s), "
                  f"{total_off_hours} off-hours alert(s), {total_bad_ip} bad IP alert(s), "
                  f"{total_rapid_ip} rapid IP change alert(s), {total_critical} critical alert(s) "
                  f"written to {alert_file}")
        else:
            print("✅ No security issues detected.")
            
        return total_alerts, total_auth_fail, total_off_hours, total_bad_ip, total_rapid_ip, total_critical
        
    except FileNotFoundError:
        print(f"❌ Error: File '{jsonl_file}' not found.")
        return 0, 0, 0, 0, 0, 0
    except Exception as e:
        print(f"❌ Error: {e}")
        return 0, 0, 0, 0, 0, 0

def main():
    """Main function"""
    print("Enhanced VPN Security Alert Scanner")
    print("=" * 50)
    print("Note: 10 authentication failure messages = 5 actual authentication failures")
    print("Note: Authentication failures are tracked within 1-hour windows")
    print("Note: Office hours are 9 AM - 5 PM")
    print("Note: Rapid IP changes (3+ different IPs within 1 hour) trigger critical alerts")
    print("=" * 50)
    
    jsonl_file = "pfsense.jsonl"
    alert_file = "alert.txt"
    bad_ip_file = "bad_ip_dataset.txt"
    
    alert_count, auth_fail_count, off_hours_count, bad_ip_count, rapid_ip_count, critical_count = check_vpn_security(jsonl_file, alert_file, bad_ip_file)
    
    # Calculate total critical messages for console output
    total_critical_messages = bad_ip_count + rapid_ip_count + critical_count
    
    if (alert_count > 0 or auth_fail_count > 0 or off_hours_count > 0 or 
        bad_ip_count > 0 or rapid_ip_count > 0 or critical_count > 0):
        print(f"\nSummary:")
        print(f"  - Duplicate connection attempts: {alert_count}")
        print(f"  - Authentication failure alerts: {auth_fail_count}")
        print(f"  - Off-hours connection alerts: {off_hours_count}")
        print(f"  - Connections from bad IPs: {bad_ip_count}")
        print(f"  - Rapid IP change alerts: {rapid_ip_count}")  # NEW
        print(f"  - Critical duplicate alerts: {critical_count}")
        print(f"  - Total critical messages: {total_critical_messages}")
        if bad_ip_count > 0 or rapid_ip_count > 0 or critical_count > 0:
            print("🚨 CRITICAL: Immediate attention required!")
    else:
        print("\nSummary: No security issues detected")

if __name__ == "__main__":
    main()

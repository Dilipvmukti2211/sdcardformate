import requests
import telnetlib
import time
import warnings
import re
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

# --- CONFIGURATION ---
SUBNET = "192.168.1"
API_USER = "admin"
API_PASS = ""
TELNET_USER = "root"
TELNET_PASS = "ambicam@123"
PORT = 80
TIMEOUT = 5

LOGIN_PROMPT = b"anyka login: "
PASS_PROMPT = b"Password: "

warnings.filterwarnings("ignore", category=DeprecationWarning)

# --- Colors & Symbols ---
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RESET = "\033[0m"

ICON_OK = "✅"
ICON_FAIL = "❌"
ICON_ALERT = "⚠️"
ICON_FORMAT = "🛠️"

# --- CSV FILE SETUP ---
TS = datetime.now().strftime("%Y%m%d_%H%M%S")
DONE_CSV = f"sd_done_report_{TS}.csv"
NOT_DONE_CSV = f"sd_not_done_report_{TS}.csv"

for f in (DONE_CSV, NOT_DONE_CSV):
    with open(f, "w", newline="") as fh:
        csv.writer(fh).writerow(["Timestamp", "IP", "Device_ID", "Result"])

# --- Utility Functions ---
def convert_to_mb(size_str):
    try:
        match = re.match(r"([0-9.]+)([a-zA-Z]?)", size_str.strip())
        if not match:
            return 0.0
        value = float(match.group(1))
        unit = match.group(2).upper()
        if unit == 'G':
            return value * 1024
        elif unit == 'M':
            return value
        elif unit == 'K':
            return value / 1024
        else:
            return value / (1024 * 1024)
    except:
        return 0.0

def csv_write(file, ip, device_id, result):
    with open(file, "a", newline="") as fh:
        csv.writer(fh).writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ip,
            device_id,
            result
        ])

def get_health_status(ip, device_id):
    try:
        tn = telnetlib.Telnet(ip, 23, timeout=10)
        tn.read_until(LOGIN_PROMPT, timeout=5)
        tn.write(TELNET_USER.encode() + b"\n")
        tn.read_until(PASS_PROMPT, timeout=5)
        tn.write(TELNET_PASS.encode() + b"\n")
        time.sleep(1)

        tn.write(b"du -sh /mnt/tf\n")
        time.sleep(2)
        raw = tn.read_very_eager().decode(errors="ignore")
        tn.write(b"exit\n")
        tn.close()

        for line in raw.splitlines():
            if "/mnt/tf" in line and "du -sh" not in line:
                size_part = line.split()[0]
                size_mb = convert_to_mb(size_part)

                if size_mb < 1.0:
                    csv_write(DONE_CSV, ip, device_id,
                              "SD card formatting done - Healthy")
                    return f"{GREEN}{ICON_OK} SD card formatting done. Healthy now!{RESET}"
                else:
                    csv_write(NOT_DONE_CSV, ip, device_id,
                              f"Formatting failed (Size: {size_part})")
                    return f"{RED}{ICON_FAIL} Formatting failed! SD card unhealthy (Size: {size_part}){RESET}"

        csv_write(NOT_DONE_CSV, ip, device_id, "Unable to determine SD size")
        return f"{YELLOW}{ICON_ALERT} Could not determine SD card size via Telnet{RESET}"

    except Exception as e:
        csv_write(NOT_DONE_CSV, ip, device_id, f"Telnet error: {e}")
        return f"{RED}{ICON_FAIL} Telnet Error: {e}{RESET}"

def fetch_device_id(ip):
    try:
        r = requests.get(
            f"http://{ip}/netsdk/system/deviceinfo",
            auth=(API_USER, API_PASS),
            timeout=TIMEOUT
        )
        if r.status_code == 200:
            j = r.json()
            return j.get("serialNumber") or j.get("UUID") or "Unknown"
        return "Unknown"
    except:
        return "Unknown"

def process_camera(ip):
    output = []

    device_id = fetch_device_id(ip)
    output.append(f"{CYAN}--- Camera: {ip} | Device ID: {device_id} ---{RESET}")

    try:
        r = requests.get(
            f"http://{ip}/NetSDK/SDCard/status2",
            auth=(API_USER, API_PASS),
            timeout=TIMEOUT
        )

        if r.status_code == 200:
            if r.json().get("Status", "").lower() == "ok":
                output.append(f"{ICON_OK} SD Card detected. Sending format request...")
                f = requests.get(
                    f"http://{ip}/NetSDK/SDCard/format",
                    auth=(API_USER, API_PASS),
                    timeout=TIMEOUT
                )

                if f.status_code == 200:
                    output.append(f"{ICON_FORMAT} Format request sent. Verifying health...")
                    time.sleep(10)
                    output.append(get_health_status(ip, device_id))
                else:
                    csv_write(NOT_DONE_CSV, ip, device_id, "Format API failed")
                    output.append(f"{RED}{ICON_FAIL} Format API failed{RESET}")
            else:
                csv_write(NOT_DONE_CSV, ip, device_id, "SD card not detected")
                output.append(f"{YELLOW}{ICON_ALERT} SD card not detected. Please insert SD card.{RESET}")

        print("\n".join(output) + "\n")

    except:
        pass  # Request exception ignored (no CSV)

def run_main():
    start = datetime.now()
    print(f"{CYAN}--- Starting Camera Scan & Health Check on {SUBNET}.0/24 ---{RESET}\n")

    ips = [f"{SUBNET}.{i}" for i in range(1, 255)]
    with ThreadPoolExecutor(max_workers=30) as ex:
        ex.map(process_camera, ips)

    print(f"{CYAN}--- All Tasks Completed in {(datetime.now()-start).total_seconds():.1f}s ---{RESET}")
    print(f"{CYAN}📄 DONE CSV     : {DONE_CSV}{RESET}")
    print(f"{CYAN}📄 NOT DONE CSV : {NOT_DONE_CSV}{RESET}")

if __name__ == "__main__":
    run_main()

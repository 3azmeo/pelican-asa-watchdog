import os
import time
import json
import logging
import zipfile
import shutil
import requests
import schedule
import docker
from mcrcon import MCRcon
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler

# -----------------------------------------------------------------------------
# CONFIGURATION & CONSTANTS
# -----------------------------------------------------------------------------
MASTER_DIR = "/clusters/asa-api"
TEMP_DIR = "/tmp/asa_update"
VERSIONS_FILE = os.path.join(MASTER_DIR, "versions.json")
LOG_DIR = "/app/logs"

# Environment Variables (Network)
PELICAN_URL = os.getenv("PELICAN_URL", "").rstrip('/')
PELICAN_API_KEY = os.getenv("PELICAN_API_KEY", "")
PELICAN_SSL_VERIFY = os.getenv("PELICAN_SSL_VERIFY", "true").lower() == "true"
# Default to localhost if not set, but Docker Compose should provide the correct IP
RCON_HOST_IP = os.getenv("RCON_HOST_IP", "127.0.0.1")

# Repos
ASA_API_REPO_URL = os.getenv("ASA_API_REPO_URL", "https://api.github.com/repos/ArkServerApi/AsaApi/releases/latest")
ASA_LOADER_REPO_URL = os.getenv("ASA_LOADER_REPO_URL", "https://api.github.com/repos/ArkServerApi/AsaApiLoader/releases/latest")

# Timeouts & Limits (CONVERTING MINUTES TO SECONDS)
STARTUP_GRACE_PERIOD = int(os.getenv("STARTUP_GRACE_PERIOD_MINUTES", "15")) * 60
STUCK_STARTING_TIMEOUT = int(os.getenv("STUCK_STARTING_TIMEOUT_MINUTES", "7")) * 60

# Strikes
MAX_STRIKES = int(os.getenv("MAX_STRIKES", "3"))
STRIKE_INTERVAL = int(os.getenv("STRIKE_INTERVAL_SECONDS", "60"))
ZOMBIE_CPU_THRESHOLD = float(os.getenv("ZOMBIE_CPU_THRESHOLD", "2.0"))

# Toggles
ENABLE_WATCHDOG = os.getenv("ENABLE_WATCHDOG", "true").lower() == "true"
ENABLE_AUTO_UPDATE = os.getenv("ENABLE_AUTO_UPDATE", "true").lower() == "true"
ENABLE_MAINTENANCE = os.getenv("ENABLE_MAINTENANCE", "true").lower() == "true"
MAINTENANCE_SCHEDULE_RAW = os.getenv("MAINTENANCE_SCHEDULE", "")
ENABLE_DISCORD = os.getenv("ENABLE_DISCORD", "false").lower() == "true"
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
ENABLE_ZOMBIE_CHECK = os.getenv("ENABLE_ZOMBIE_CHECK", "true").lower() == "true"

# Update Restart Logic
AUTO_RESTART_ON_UPDATE = os.getenv("AUTO_RESTART_ON_UPDATE", "false").lower() == "true"
AUTO_RESTART_DURATION_MINUTES = int(os.getenv("AUTO_RESTART_DURATION_MINUTES", "30"))

# Docker Client
try:
    docker_client = docker.from_env()
except Exception as e:
    print(f"CRITICAL: Docker Socket Error: {e}")
    exit(1)

# Global State
maintenance_mode = False
server_strikes = {}  # Tracks strikes {container_id: count}

# -----------------------------------------------------------------------------
# LOGGING & DISCORD
# -----------------------------------------------------------------------------
class DiscordHandler(logging.Handler):
    def emit(self, record):
        if not ENABLE_DISCORD or not DISCORD_WEBHOOK_URL:
            return
        try:
            msg = self.format(record)
            # Send log as code block for readability
            payload = {"content": f"`{msg}`"}
            requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=2)
        except:
            pass

if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

logger = logging.getLogger("ASA_Watchdog")
logger.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')

console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# Modified: Daily rotation, keep 7 days
file_handler = TimedRotatingFileHandler(os.path.join(LOG_DIR, "watchdog.log"), when="D", interval=1, backupCount=7)
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

discord_handler = DiscordHandler()
discord_handler.setFormatter(formatter)
logger.addHandler(discord_handler)

# -----------------------------------------------------------------------------
# MAINTENANCE
# -----------------------------------------------------------------------------
def enter_maintenance():
    global maintenance_mode
    maintenance_mode = True
    logger.info(">>> MAINTENANCE STARTED. Watchdog sleeping.")

def exit_maintenance():
    global maintenance_mode
    maintenance_mode = False
    logger.info("<<< MAINTENANCE ENDED. Resuming checks.")

def setup_schedule():
    if not ENABLE_MAINTENANCE or not MAINTENANCE_SCHEDULE_RAW:
        return
    try:
        ranges = MAINTENANCE_SCHEDULE_RAW.split(',')
        for rng in ranges:
            if '-' in rng:
                start_time, end_time = rng.split('-')
                schedule.every().day.at(start_time.strip()).do(enter_maintenance)
                schedule.every().day.at(end_time.strip()).do(exit_maintenance)
                logger.info(f"Scheduled Maintenance: {start_time} to {end_time}")
    except Exception as e:
        logger.error(f"Error parsing schedule: {e}")

# -----------------------------------------------------------------------------
# PELICAN API
# -----------------------------------------------------------------------------
def get_server_status_api(uuid):
    if not PELICAN_URL or not PELICAN_API_KEY:
        return None
    headers = {
        "Authorization": f"Bearer {PELICAN_API_KEY}",
        "Accept": "application/json"
    }
    try:
        url = f"{PELICAN_URL}/api/client/servers/{uuid}/resources"
        resp = requests.get(url, headers=headers, verify=PELICAN_SSL_VERIFY, timeout=5)
        if resp.status_code == 200:
            return resp.json().get('attributes', {}).get('current_state', 'offline')
        return None
    except:
        return None

# -----------------------------------------------------------------------------
# HELPER: RESTART SEQUENCE
# -----------------------------------------------------------------------------
def rcon_command(port, password, command):
    try:
        # Using configured RCON_HOST_IP (Private Network IP)
        with MCRcon(RCON_HOST_IP, password, port=port, timeout=5) as mcr:
            return mcr.command(command)
    except:
        return None

def graceful_restart_sequence(target):
    p = target['port']
    pwd = target['password']
    name = target['name']

    logger.info(f"Initiating Update Restart Sequence for {name}...")

    if AUTO_RESTART_DURATION_MINUTES > 0:
        remaining = AUTO_RESTART_DURATION_MINUTES
        while remaining > 0:
            if remaining <= 5:
                if remaining == 5:
                    rcon_command(p, pwd, "ServerChat Server will restart in 5 minutes log off now")
                else:
                    rcon_command(p, pwd, f"ServerChat Server will restart in {remaining} minutes")
            elif remaining % 5 == 0:
                 rcon_command(p, pwd, f"ServerChat Server will restart in {remaining} minutes")
            
            time.sleep(60)
            remaining -= 1
        
        rcon_command(p, pwd, "SaveWorld")
        time.sleep(5)
        rcon_command(p, pwd, "ServerChat World have been Saved Good Bye")
        time.sleep(5)
    else:
        # Immediate
        rcon_command(p, pwd, "SaveWorld")
        time.sleep(5)

    logger.info(f"Restarting container {name} to apply update.")
    try:
        target['container'].restart()
    except Exception as e:
        logger.error(f"Docker restart failed for {name}: {e}")

# -----------------------------------------------------------------------------
# UPDATE LOGIC
# -----------------------------------------------------------------------------
def smart_copy_files(src, dst):
    for root, dirs, files in os.walk(src):
        rel_path = os.path.relpath(root, src)
        dest_dir = os.path.join(dst, rel_path)
        if not os.path.exists(dest_dir):
            os.makedirs(dest_dir)
        for file in files:
            s_file = os.path.join(root, file)
            d_file = os.path.join(dest_dir, file)
            if file.lower().endswith(('.dll', '.exe', '.pdb', '.so')):
                shutil.copy2(s_file, d_file)
            elif not os.path.exists(d_file):
                shutil.copy2(s_file, d_file)

def check_and_update(repo_name, repo_url, versions_data):
    try:
        resp = requests.get(repo_url)
        if resp.status_code != 200: return False
        
        data = resp.json()
        latest_tag = data.get("tag_name")
        if not latest_tag or latest_tag == versions_data.get(repo_name):
            return False

        logger.info(f"New update found for {repo_name}: {latest_tag}")

        download_url = next((a["browser_download_url"] for a in data.get("assets", []) if a["name"].endswith(".zip")), None)
        if not download_url: return False

        if not os.path.exists(TEMP_DIR): os.makedirs(TEMP_DIR)
        zip_path = os.path.join(TEMP_DIR, "update.zip")

        with requests.get(download_url, stream=True) as r:
            with open(zip_path, 'wb') as f:
                shutil.copyfileobj(r.raw, f)

        with zipfile.ZipFile(zip_path, 'r') as z:
            z.extractall(TEMP_DIR)
        
        os.remove(zip_path)
        smart_copy_files(TEMP_DIR, MASTER_DIR)
        shutil.rmtree(TEMP_DIR)

        versions_data[repo_name] = latest_tag
        with open(VERSIONS_FILE, 'w') as f:
            json.dump(versions_data, f)
        return True
    except Exception as e:
        logger.error(f"Update error {repo_name}: {e}")
        return False

def run_update_process():
    if not ENABLE_AUTO_UPDATE: return ("None", False)

    versions = {}
    if os.path.exists(VERSIONS_FILE):
        try:
            with open(VERSIONS_FILE, 'r') as f: versions = json.load(f)
        except: versions = {}

    updated_api = check_and_update("AsaApi", ASA_API_REPO_URL, versions)
    updated_loader = check_and_update("AsaApiLoader", ASA_LOADER_REPO_URL, versions)

    update_status = "None"
    restart_triggered = False

    if updated_api or updated_loader:
        update_status = "Applied"
        if AUTO_RESTART_ON_UPDATE:
            logger.info("Update detected. Triggering restart for all servers...")
            targets = get_asa_targets()
            for t in targets:
                graceful_restart_sequence(t)
            restart_triggered = True
    
    return (update_status, restart_triggered)

# -----------------------------------------------------------------------------
# WATCHDOG CORE
# -----------------------------------------------------------------------------
def get_asa_targets():
    targets = []
    try:
        containers = docker_client.containers.list()
        for c in containers:
            env = {k.split('=',1)[0]:k.split('=',1)[1] for k in c.attrs['Config']['Env']}
            if 'RCON_PORT' in env and 'ARK_ADMIN_PASSWORD' in env:
                
                # Try to get Session Name from Env, remove quotes if present
                raw_name = env.get('SESSION_NAME', c.name)
                display_name = raw_name.replace('"', '').replace("'", "").strip()

                targets.append({
                    'container': c,
                    'name': display_name,
                    'id': c.id,
                    'port': int(env['RCON_PORT']),
                    'password': env['ARK_ADMIN_PASSWORD'],
                    'uuid': env.get('P_SERVER_UUID', 'unknown')
                })
    except Exception as e:
        logger.error(f"Error scanning containers: {e}")
    return targets

def kill_server(container, display_name, reason):
    logger.warning(f"KILLING {display_name}. Reason: {reason}")
    try:
        container.restart()
        if container.id in server_strikes: del server_strikes[container.id]
    except Exception as e:
        logger.error(f"Failed to kill/restart {display_name}: {e}")

def process_targets():
    if not ENABLE_WATCHDOG:
        return {"total": 0, "healthy": 0, "issues": 0, "warming_up": 0}

    targets = get_asa_targets()
    stats = {"total": len(targets), "healthy": 0, "issues": 0, "warming_up": 0}
    
    for t in targets:
        c = t['container']
        c_id = t['id']
        display_name = t['name']

        start_dt = datetime.fromisoformat(c.attrs['State']['StartedAt'].replace('Z', '+00:00'))
        uptime = (datetime.now(start_dt.tzinfo) - start_dt).total_seconds()

        # 1. API Check
        api_status = get_server_status_api(t['uuid'])
        if not api_status:
            api_status = "running" if c.status == "running" else "offline"

        # RULE A: STUCK STARTING (API: Starting > Timeout)
        if api_status == "starting":
            if uptime > STUCK_STARTING_TIMEOUT:
                kill_server(c, display_name, f"Stuck at 'starting' for {int(uptime)}s")
                stats["issues"] += 1
            else:
                 # Still within normal starting time
                 stats["warming_up"] += 1
            continue

        # RULE B: GRACE PERIOD (Immunity Check)
        if uptime < STARTUP_GRACE_PERIOD:
            uptime_min = int(uptime / 60)
            grace_min = int(STARTUP_GRACE_PERIOD / 60)
            logger.info(f"Server {display_name} is warming up (Uptime: {uptime_min}m/{grace_min}m). Skipping checks.")
            stats["warming_up"] += 1
            # Still considered healthy as it is booting normally
            stats["healthy"] += 1
            continue

        # RULE C: RUNNING BUT DEAD (Strikes)
        if api_status == "running":
            rcon_response = rcon_command(t['port'], t['password'], "ListPlayers")

            if rcon_response is not None:
                if c_id in server_strikes: del server_strikes[c_id]
                stats["healthy"] += 1
            else:
                current_strikes = server_strikes.get(c_id, 0) + 1
                server_strikes[c_id] = current_strikes
                stats["issues"] += 1
                stats["healthy"] += 1 # Technically running, just striking

                logger.warning(f"Strike {current_strikes}/{MAX_STRIKES} for {display_name} (RCON Unresponsive)")

                if current_strikes >= MAX_STRIKES:
                    kill_server(c, display_name, "Max Strikes Reached (RCON Dead)")
    
    return stats

# -----------------------------------------------------------------------------
# MAIN LOOP
# -----------------------------------------------------------------------------
def main():
    logger.info("--- ASA WATCHDOG STARTED (V26) ---")
    setup_schedule()
    
    # Initial Update Check
    update_info = run_update_process()
    last_update_status = update_info[0]

    last_strike_check = time.time()
    last_update_check = time.time()
    
    # Check updates every 1 hour
    UPDATE_CHECK_INTERVAL = 3600 

    while True:
        schedule.run_pending()

        if maintenance_mode:
            time.sleep(60)
            continue

        current_time = time.time()

        # 1. Auto-Update Check
        if (current_time - last_update_check) > UPDATE_CHECK_INTERVAL:
            update_info = run_update_process()
            last_update_status = update_info[0]
            last_update_check = current_time

        # 2. Watchdog Logic & Heartbeat
        if (current_time - last_strike_check) > STRIKE_INTERVAL:
            stats = process_targets()
            
            # Heartbeat Log
            logger.info(
                f"Loop Check: {stats['total']} Servers | "
                f"{stats['healthy']} Healthy | "
                f"{stats['issues']} Issues | "
                f"Warming Up: {stats['warming_up']} | "
                f"Updates: {last_update_status}"
            )
            
            last_strike_check = current_time

        time.sleep(5)

if __name__ == "__main__":
    main()

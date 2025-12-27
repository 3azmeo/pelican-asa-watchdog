# ASA Pelican Watchdog (Auto-Manager & Central Sync)

## 🚀 The Missing Piece for Pelican Panel & ARK: Survival Ascended
Running a cluster of ARK servers on Pelican Panel is great, but server owners often face two major headaches:
1.  **"Zombie Servers":** The panel says the server is `Running` (Green), but players cannot join, and RCON is dead.
2.  **AsaApi Management:** Manually copying `version.dll` and plugin files to every single server after every update is a nightmare.

**This project solves both.**

It is a "Sidecar" Docker container that runs alongside your game servers. It actively monitors their health via RCON/API, handles crashes that Pelican can't see, and centralizes your config/plugins.

---

## ✨ Key Features

### 🛡️ Smart Watchdog & Crash Detection
* **Zombie Killer:** Detects servers that are "technically running" (consuming RAM/CPU) but are unresponsive to RCON or players. It kills them and restarts them automatically.
* **Stuck-at-Starting Fix:** Detects servers that get stuck in the `Starting` phase for too long and reboots them.
* **Smart Grace Period:** Knows when a server is just "warming up" (booting) and won't kill it accidentally.

### 💉 Auto AsaApi & Plugin Injection
* **Centralized Management:** Mount one folder (`/clusters/asa-api`) containing your `version.dll`, `config.json`, and Plugins.
* **Auto-Injection:** When a server starts, this tool automatically injects the latest API files. No more manual file transfers for 10+ servers!
* **Auto-Update:** The watchdog checks GitHub for AsaApi & Loader updates, downloads them, and applies them automatically.

### 🔄 Central Configuration Sync
* **One Config to Rule Them All:** Manage your `Game.ini` and `GameUserSettings.ini` in one central folder. The tool syncs them to all your servers on boot. Perfect for clusters with shared settings.

### ⚙️ 100% Modular (Toggle Everything)
* **You are in control.** Don't want the Auto-Update? Turn it off. Just want the Watchdog? Enable only that.
* Everything is controlled via simple Environment Variables in `docker-compose.yml`.

---

### 1. Directory Structure (Central Hub)
You need to create specific directories on your host machine. These folders will be mounted into the container via `docker-compose.yml`.

Recommended structure:

```text
/clusters/
├── asa-api/                 # (Required) Master folder. Must match the volume in docker-compose.
│   ├── version.dll          # The main API loader file
│   ├── config.json          # AsaApi configuration
│   └── Plugins/             # Put all your plugins here (e.g., Shop, Permissions)
│
├── asa-ini-config/          # (Required) Master folder. Must match the volume in docker-compose.
│   ├── Game.ini             # Global Game settings
│   └── GameUserSettings.ini # Global User settings
│
└── asa-watchdog/            # (Optional Location) You can place project files anywhere you like.
    ├── docker-compose.yml
    ├── main.py
    ├── gen.py
    └── Dockerfile
```
### ⚠️ Important: Required DLL Files

While the container automatically downloads **AsaApi**, you **MUST** manually provide the Microsoft Visual C++ Runtime files if your server environment doesn't have them.

**Required Files:**
1.  Download these specific DLLs (Google them or copy from your PC):
    * `vcruntime140.dll`
    * `vcruntime140_1.dll`
    * `msvcp140.dll`
    * `concrt140.dll`
2.  Place them directly inside your central host folder: `/clusters/asa-api/` (Do not put them in a subfolder).
3.  **Restart the container/servers.**

*Note: The script will automatically inject these files into every game server on startup.*

---

### 2. Pelican Panel API Key (Client API)
*Note: These steps are accurate as of **Dec 27, 2025**. Panel UI might change in the future.*

The Watchdog needs a **Client API Key** to check server status.

1.  **Navigate to API Keys:**
    * Click your **Profile Picture**.
        * *Home Page:* Located at the **Top Right**.
        * *Admin Page:* Located at the **Bottom Left**.
    * Select **Profile** (then click the **API Keys** tab if needed).
2.  **Create New Key:**
    * **Description:** `ASA Watchdog`
    * **Allowed IPs:** Leave empty (or enter Docker host IP).
3.  **Save & Copy (Crucial Step):**
    * Click the **Blue Save Button** (Top Right, under profile pic).
    * ⚠️ **IMPORTANT:** A notification/alert will appear on the **top right** containing the full long key (starts with `pacc_`).
    * **Copy this key immediately.** Do NOT copy the short identifier shown in the list below; that is not the API key.
    * *Example format:* `pacc_4HN8U6XMewA1uZ9zp5y6CWwEndfXoTk3gvpltk9zRhR`

---

## 📦 Installation

### 1. Create Docker Compose File
Create a file named `docker-compose.yml` inside your project folder (`/clusters/asa-watchdog/`) and paste the following content.

⚠️ **Configuration Required:** You MUST change `PELICAN_URL`, `PELICAN_API_KEY`, and `RCON_HOST_IP`.

```yaml
services:
  asa-watchdog:
    build: .
    image: 3azmeo/pelican-asa-watchdog:latest
    container_name: pelican-asa-watchdog
    restart: unless-stopped
    environment:
      - TZ=Asia/Kuwait
      
      # --- Pelican Panel Connection (REQUIRED) ---
      - PELICAN_URL=https://example.com
      - PELICAN_API_KEY=pacc_YOUR_KEY
      - PELICAN_SSL_VERIFY=true
      
      # --- Timeouts (IN MINUTES) ---
      # Time to ignore server checks after boot (Set to 0 to disable)
      - STARTUP_GRACE_PERIOD_MINUTES=6
      # Time to kill server if stuck at 'starting' state via API
      - STUCK_STARTING_TIMEOUT_MINUTES=7
      
      # --- Strike System (For Running Servers) ---
      - MAX_STRIKES=3
      # Time in seconds between strikes (Keep this in seconds for precision)
      - STRIKE_INTERVAL_SECONDS=60
      - ZOMBIE_CPU_THRESHOLD=2.0
      
      # --- Features Toggles ---
      - ENABLE_WATCHDOG=true
      - ENABLE_AUTO_UPDATE=true
      - ENABLE_MAINTENANCE=true
      - ENABLE_GLOBAL_INI=true
      - ENABLE_DISCORD=false
      - ENABLE_ZOMBIE_CHECK=true
      
      # --- Auto Update Settings ---
      - ASA_API_REPO_URL=https://api.github.com/repos/ArkServerApi/AsaApi/releases/latest
      - ASA_LOADER_REPO_URL=https://api.github.com/repos/ArkServerApi/AsaApiLoader/releases/latest
      - AUTO_RESTART_ON_UPDATE=false
      # Duration in MINUTES
      - AUTO_RESTART_DURATION_MINUTES=30
      
      # --- Maintenance Schedule (24h Format) ---
      - MAINTENANCE_SCHEDULE=07:00-07:50,19:00-19:50
      
      # --- Notifications ---
      - DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
      
      # --- Network ---
      - RCON_HOST_IP=192.168.1.1

    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - /clusters/asa-api:/clusters/asa-api
      - /clusters/asa-ini-config:/clusters/asa-ini-config
      - ./logs:/app/logs

```
---

### 2. Start the Container
Run the following command to start the watchdog:
```bash
docker compose up -d
```
# Check the logs to ensure it connected to your panel
```bash
docker compose logs -f

```
---
## 🔌 Pelican Panel Integration (Mounts)

For the "Central Sync" to work, you must first allow the node to access the host directory.

### 1. Configure Daemon (SSH Required)
You need to edit the Pelican configuration file on your node (Host Machine).

1.  Open the configuration file:
    ```bash
    nano /etc/pelican/config.yml

2.  Find the `allowed_mounts:` section.
3.  Add `- /clusters` to the list. It should look like this:
    ```yaml
    allowed_mounts:
      - /clusters

4.  Save and exit (`Ctrl+X`, then `Y`, then `Enter`).
5.  Restart the Pelican service to apply changes:
    ```bash
    systemctl restart wings

---

### 2. Create Mounts (Admin Panel)
Go to **Admin** -> **Mounts** -> **Create New**.

#### A. Create "AsaApi" Mount
* **Name:** `AsaApi Central`
* **Description:** Central folder for DLLs and Plugins.
* **Source:** `/clusters/asa-api`
* **Target:** `/home/container/asa-api`
* **Read Only:** `No`
* **Assignments (Right Side):**
    * **Eggs:** Select `ARK: Survival Ascended` (or your specific egg).
    * **Nodes:** Select the Node where your servers are running.

#### B. Create "Global INI" Mount
* **Name:** `Global INI Config`
* **Description:** Central Game.ini and GameUserSettings.ini.
* **Source:** `/clusters/asa-ini-config`
* **Target:** `/home/container/asa-ini-config`
* **Read Only:** `Yes`
* **Assignments (Right Side):**
    * **Eggs:** Select `ARK: Survival Ascended`.
    * **Nodes:** Select the Node where your servers are running.

> ⚠️ **CRITICAL:** The **Target** paths must be exactly `/home/container/asa-api` and `/home/container/asa-ini-config`.
>
> The auto-generated script is hardcoded to look for these specific folders. **Do not change the Target path**, or the sync/injection will fail.

### 3. Attach Mounts to Servers
1.  Go to **Admin** -> **Servers** -> Select the target server.
2.  Click on the **Mounts** tab.
3.  **Enable Mounts:** Check the box next to `AsaApi Central` and `Global INI Config`.
4.  **Save:** Click the **Blue Save Icon** (usually on the right side).
5.  **Restart the server** once to ensure folders are created.

---

## 🚀 Usage: Startup Command Generator

Instead of manually editing startup scripts (which is risky), this container includes a smart **Generator Tool** that injects the sync logic safely.

### How to use:

1.  **Copy Original Command:**
    * Go to your Pelican Panel -> **Startup** tab.
    * Copy the entire **Startup Command** (it usually starts with `proton run...` or includes `trap rmv...`).

2.  **Run the Generator:**
    * Open your terminal (host machine).
    * Run this command to enter the interactive tool:
    ```bash
    docker exec -it pelican-asa-watchdog python gen.py
    ```

3.  **Follow the Prompts:**
    * **Paste:** Paste your original command when asked.
    * **Select Mode:**
        * `1) Full Package`: Injects both AsaApi and Global INI sync.
        * `2) INI Only`: Injects only the config sync.
        * `3) AsaApi Only`: Injects only the API logic.

4.  **Update Pelican:**
    * The tool will generate a new command block.
    * Copy it and replace the **Startup Command** in your Pelican Panel.
    * **Restart the Server.**

### ✅ Verification
Check your server console logs during startup. You should see messages like:
* `--- [3azmeo Script] Syncing Central INI Files ---`
* `--- [3azmeo Script] AsaApi Injected...`

---

## ⚙️ Configuration Reference (Environment Variables)

You can tweak the behavior of the watchdog by editing the `docker-compose.yml` file.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `RCON_HOST_IP` | `192.168.1.1` | **CRITICAL:** Do NOT use `127.0.0.1`. You must use the actual LAN IP of your host machine so the container can reach the game ports. |
| `STARTUP_GRACE_PERIOD_MINUTES` | `6` | Time (in mins) to allow server to boot/warm up before the watchdog starts checking it. |
| `STUCK_STARTING_TIMEOUT_MINUTES` | `7` | If a server stays in "Starting" state for this long, it gets killed. |
| `MAX_STRIKES` | `3` | Number of failed checks (RCON dead) before restarting the server. |
| `STRIKE_INTERVAL_SECONDS` | `60` | Time (in seconds) between each check loop. |
| `ENABLE_AUTO_UPDATE` | `true` | Automatically checks/downloads new AsaApi versions from GitHub. |
| `AUTO_RESTART_ON_UPDATE` | `false` | If `true`, it triggers a **Graceful Countdown** (based on duration below) sending chat warnings every 5 mins before restarting. |
| `AUTO_RESTART_DURATION_MINUTES` | `30` | The countdown duration if auto-restart is enabled. |

---

## ❓ Troubleshooting

### Common Issues

**1. `[Errno 111] Connection refused` in logs:**
* **Cause:** The container cannot reach your game server RCON port.
* **Fix:**
    * Check `RCON_HOST_IP` in `docker-compose.yml`. It MUST be your LAN IP (e.g., `192.168.1.50`), **not** `127.0.0.1` or `localhost`.
    * Ensure your game server has `?RCONEnabled=True` and a valid `?RCONPort=...`.

**2. Files are not syncing to the server:**
* **Cause:** Wrong Mount paths or Startup Command not updated.
* **Fix:**
    * Verify Mount Targets in Panel are exactly `/home/container/asa-api` and `/home/container/asa-ini-config`.
    * Did you run `gen.py` and update the Startup Command in Pelican? If you only attached mounts but didn't update the command, the sync script won't run.

**3. Watchdog kills server too early:**
* **Cause:** Server takes longer than 6 minutes to boot.
* **Fix:** Increase `STARTUP_GRACE_PERIOD_MINUTES` in the compose file (e.g., set to `10` or `15`).

---

### 👨‍💻 Credits
**Project Developed by:** [3azmeo]
* **Goal:** Making ARK: Survival Ascended server management on Pelican Panel automated and stress-free.
* **License:** [MIT License](https://opensource.org/licenses/MIT) - Provided "AS IS" without warranty.


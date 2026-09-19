# 24/7 Cloud Running & Deployment Guide

> **"I can't open my laptop always, so where and how do we run this?"**

This guide provides practical, step-by-step solutions to run your BookMyShow Monitor **24 hours a day, 7 days a week in the cloud** — for **free** or under **\$4/month** — so you never miss a ticket release, even while your laptop is closed, sleeping, or powered off.

---

## The Best Way to Run: Cloud VPS + Telegram Remote Control

```mermaid
flowchart LR
    CloudServer["Cloud VPS (Free / $4/mo)<br/>Runs 24/7 in Background<br/>• Docker / Headless Firefox<br/>• Web Dashboard (:8000)"]
    TelegramPush["Telegram Servers<br/>Instant Push Network"]
    Phone["Your Mobile Phone<br/>• Instant Alert Banners<br/>• 1-Click Booking Links<br/>• Remote Control (/movie, /check_now)"]

    CloudServer -->|"Scrapes BMS every 5m"| CloudServer
    CloudServer -->|"Push Change"| TelegramPush
    TelegramPush -->|"Instant Sound/Vibration Alert"| Phone
    Phone -->|"Commands (/movie, /status)"| CloudServer
```

Once deployed on a cloud server:
1. **The monitor runs 24/7 continuously**, checking BookMyShow every few minutes.
2. **Instant push alerts** with direct booking links go straight to Telegram on your phone.
3. **You can control everything from your phone**: change movies (`/movie Daayra`), filter formats (`/formats dolby atmos`), or run immediate checks (`/check_now`) without ever opening a computer!

---

## Option 1: 100% Free Forever Cloud VPS (Oracle Cloud Always Free) ⭐ *RECOMMENDED*

Oracle Cloud offers a genuine **Always Free Tier** that never expires and has more than enough power to run Playwright Firefox indefinitely.

### Specs Included Free:
- **VM Type**: Ampere ARM (up to 4 OCPU cores, 24 GB RAM) or AMD Compute (1 core, 1 GB RAM).
- **Cost**: **$0.00 / month forever**.

### Step-by-Step Setup:
1. **Create an Account**:
   - Go to [oracle.com/cloud/free](https://www.oracle.com/cloud/free/) and sign up.
2. **Create Compute Instance**:
   - In Oracle Cloud Console, click **Create a VM instance**.
   - Image: **Ubuntu 24.04** or **Ubuntu 22.04 Minimal**.
   - Shape: **VM.Standard.A1.Flex** (Ampere) or **VM.Standard.E2.1.Micro**.
   - Download the generated SSH private key (`ssh-key.key`).
3. **Connect to Your VM from Windows**:
   ```powershell
   ssh -i path\to\ssh-key.key ubuntu@<YOUR_SERVER_PUBLIC_IP>
   ```
4. **Install Docker in 1 Command**:
   ```bash
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh
   sudo usermod -aG docker ubuntu
   newgrp docker
   ```
5. **Clone & Launch Monitor**:
   ```bash
   git clone <YOUR_GIT_REPO_URL>
   cd Project_B

   # Copy or create your .env with your Telegram bot token
   nano .env
   # Add:
   # TELEGRAM_BOT_TOKEN="your_token"
   # TELEGRAM_CHAT_ID="your_chat_id"
   # MOVIE_TITLE="Resident Evil"

   # Start 24/7 in background
   docker compose up -d
   ```
6. **Verify It's Running**:
   ```bash
   docker compose logs -f
   ```
   You can now close your laptop and disconnect SSH. The container will run 24/7.

---

## Option 2: Low-Cost Cloud VPS ($3.50 – $5 / month)

If you prefer an instant 1-click cloud provider:

| Provider | Recommended Plan | Price |
|---|---|---|
| **Hetzner Cloud** | CX22 (2 vCPU, 4GB RAM) | ~€3.79 / mo (~$4.10) |
| **DigitalOcean** | Basic Droplet (1 vCPU, 1GB RAM) | $4.00 / mo |
| **Linode / Akamai** | Nanode (1 vCPU, 1GB RAM) | $5.00 / mo |

### 1-Click Launch:
1. Create an Ubuntu 24.04 droplet.
2. SSH into your droplet and run:
   ```bash
   git clone <YOUR_GIT_REPO_URL>
   cd Project_B
   docker compose up -d
   ```

---

## Option 3: Running with Linux `systemd` (Without Docker)

If you prefer running directly in Python on a Linux VPS without Docker:

1. **Install dependencies**:
   ```bash
   sudo apt update && sudo apt install -y python3-venv python3-pip git
   git clone <YOUR_REPO_URL> ~/bms-monitor
   cd ~/bms-monitor
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   playwright install-deps firefox
   playwright install firefox
   ```

2. **Create a background system service**:
   ```bash
   sudo nano /etc/systemd/system/bms-monitor.service
   ```
   Paste the following service configuration:
   ```ini
   [Unit]
   Description=BookMyShow 24/7 Movie Monitor
   After=network.target

   [Service]
   Type=simple
   User=ubuntu
   WorkingDirectory=/home/ubuntu/bms-monitor
   ExecStart=/home/ubuntu/bms-monitor/.venv/bin/python main.py --web --host 0.0.0.0 --port 8000
   Restart=always
   RestartSec=10
   EnvironmentFile=/home/ubuntu/bms-monitor/.env

   [Install]
   WantedBy=multi-user.target
   ```

3. **Enable and Start**:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now bms-monitor
   ```

4. **Check Status**:
   ```bash
   sudo systemctl status bms-monitor
   ```

---

## Option 4: Low-Power Home Server / Raspberry Pi / Old Laptop

If you have a Raspberry Pi 4/5 or an old laptop sitting at home:
1. Install Linux (Ubuntu or Raspberry Pi OS 64-bit).
2. Configure lid close behavior on laptops:
   ```bash
   # In /etc/systemd/logind.conf:
   HandleLidSwitch=ignore
   ```
3. Run `docker compose up -d` or run in a `tmux` session:
   ```bash
   tmux new -s bms
   python main.py
   # Press Ctrl+B then D to detach
   ```

---

## Quick Reference: Phone Remote Controls via Telegram

Once running on your cloud server, use these commands on Telegram:

| Command | Action |
|---|---|
| `/status` | View current status, active movie, format filters, and last check |
| `/movie <title>` | Switch monitored movie to any film (e.g. `/movie Daayra`) |
| `/movies` | See list of movies currently playing in Hyderabad |
| `/formats <list>` | Set screen format alerts (e.g. `/formats dolby atmos, pcx` or `/formats all`) |
| `/theatres` | View favourite cinemas |
| `/theatre_mode <fav|all>` | Switch between favourite cinemas only vs all cinemas |
| `/check_now` | Force an instant BookMyShow check right now |
| `/stop_monitor` | Pause checks |
| `/start_monitor` | Resume checks |


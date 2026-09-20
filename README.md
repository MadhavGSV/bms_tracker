# BookMyShow Movie Show Monitor — Hyderabad

A resilient, automated showtime monitoring system designed specifically for BookMyShow Hyderabad with built-in Cloudflare anti-bot defense bypass, Telegram Bot alerts, a modern Web Dashboard, and screen format filtering.

---

## Key Capabilities

- **Cloudflare Anti-Bot Defense Bypass**: Uses headless Firefox via Playwright with isolated context cycling, ensuring BookMyShow's Cloudflare Turnstile and rate limit defenses are never triggered.
- **Deep JSON State Extraction**: Extracts structured data directly from `window.__INITIAL_STATE__` rather than fragile CSS selectors, guaranteeing accurate dates, venues, showtimes, session IDs, formats, and booking links.
- **Complete Change Detection**:
  - 🎟️ **Booking Opened**: Detects transition from "Coming Soon" / unavailable to bookable tickets.
  - 🏛️ **New Theatre Added**: Detects newly added venues (supports *All Theatres* and *Favourite Theatres* modes).
  - 🔔 **New Show Added**: Instantly notifies when a new showtime appears.
  - 🎦 **Screen Format Filtering**: Filter alerts specifically for **Dolby Atmos**, **PCX Screen**, **IMAX**, **4DX**, **Barco Laser**, **2D**, or **3D**.
  - 📅 **New Date Available**: Detects when a new date opens up in the BookMyShow date carousel.
  - ⏰ **Show Timing Changed**: Detects when an existing show's timing is rescheduled.
  - ❌ **Removed Show**: Configurable alerts for cancelled or removed shows.
- **Modern Web Dashboard**:
  - Interactive web UI at `http://localhost:8000` with dark-mode aesthetic.
  - Toggle alert rules, select format tags, manage favourite cinemas, pick movies from active BMS listings, and browse live showtimes with 1-click booking links.
- **24/7 Cloud Deployment**:
  - Turnkey `Dockerfile` and `docker-compose.yml`.
  - Step-by-step guide for hosting on **100% Free Forever Cloud VPS** (Oracle Cloud Always Free Tier / AWS / GCP) or low-cost VPS ($4/mo) so your laptop doesn't need to stay open.
- **Zero-Spam & Deduplication**:
  - Baseline initialization: The first check records current state without spamming notifications for already existing shows.
  - Fingerprinted change tracking: Bot restarts and repeat checks never produce duplicate notifications.
- **Full Telegram Bot Remote Control**:
  - Control the monitor directly from your phone on the go without touching a computer.

---

## Quick Start

### 1. Environment Setup

Make sure you activate the virtual environment:
```powershell
.venv\Scripts\activate
```

If setting up on a new machine:
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install firefox
```

### 2. Configure Telegram Bot (Optional)

Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
Edit `.env` and provide your bot token and chat ID:
- **`TELEGRAM_BOT_TOKEN`**: From `@BotFather` on Telegram.
- **`TELEGRAM_CHAT_ID`**: From `@userinfobot` on Telegram.

*(If no Telegram credentials are provided, notifications are cleanly logged to the console in dry-run mode.)*

---

## Running the System

### A. Run with Web Dashboard & Continuous Monitoring (Default)
```powershell
python main.py
```
Open **`http://localhost:8000`** in your browser to access the Web Dashboard.

### B. Run Only Web Dashboard (UI Mode)
```powershell
python main.py --web-only
```

### C. Single Check Run (CLI Mode)
```powershell
python main.py --movie "Resident Evil" --check-once --dry-run
```

### D. List Currently Playing Movies in Hyderabad
```powershell
python main.py --list-movies
```

---

## 24/7 Cloud Deployment (No Laptop Needed)

See **[`DEPLOYMENT_GUIDE.md`](./DEPLOYMENT_GUIDE.md)** for detailed instructions.

### 1-Command Startup with Docker Compose:
```bash
docker compose up -d
```
The container runs 24/7 in the background with Playwright Firefox and the Web Dashboard on port 8000, sending alerts straight to your phone via Telegram!

---

## Telegram Bot Commands

### User Commands
| Command | Description |
|---|---|
| `/start` | Claim admin (if first run) or request access |
| `/join <code>` | Redeem private invite code for instant access |
| `/alert <movie> [\| theatre] [\| format]` | Create / update a ticket alert |
| `/my_alerts` | View your active ticket alert rules |
| `/movies` | List active movies currently playing in Hyderabad |
| `/theatre_formats [cinema]` | Look up screen/audio formats supported by cinemas |
| `/status` | View current monitoring status, movie, format filter, dates, mode, and last check |
| `/check_now` | Trigger an immediate check cycle on BookMyShow |
| `/movie <title or url>` | Change the monitored movie |
| `/formats <list>` | Filter alerts by screen format (e.g. `/formats dolby atmos, pcx` or `/formats all`) |
| `/dates` | List currently monitored dates |
| `/add_date <YYYY-MM-DD>` | Add a date to monitor (e.g. `/add_date 2026-09-24`) |
| `/remove_date <YYYY-MM-DD>` | Remove a date from monitoring |
| `/theatres` | View favourite theatres and current mode |
| `/theatre_mode <all\|fav>` | Switch between All Theatres or Favourite Theatres only |
| `/add_theatre <name>` | Add a favourite theatre (e.g. `/add_theatre Cinepolis`) |
| `/remove_theatre <name>` | Remove a favourite theatre |
| `/interval <minutes>` | Change check interval in minutes (e.g. `/interval 5`) |
| `/notify` | View or toggle alert types (`new_show`, `new_theatre`, `booking_open`, etc.) |
| `/feedback <msg>` | Send bug reports, suggestions, or feedback to admin |
| `/start_monitor` | Resume periodic checks |
| `/stop_monitor` | Pause periodic checks |

### 👑 Admin & Privacy Controls (Owner Only)
| Command | Description |
|---|---|
| `/invite` | Generate a 1-time private invite code (e.g. `BMS-A1B2C3`) |
| `/users` | List authorized users and pending access requests |
| `/approve <user_id>` | Manually approve access for a user |
| `/revoke <user_id>` | Remove a user from authorized access |
| *Inline Buttons* | 1-click **[✅ Approve]** or **[❌ Reject]** buttons sent directly to Admin upon new request |

---

## Running Tests

Run the complete test suite (28 unit tests and live integration tests) with `pytest`:
```powershell
.venv\Scripts\pytest -v
```


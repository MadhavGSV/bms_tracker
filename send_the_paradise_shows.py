"""Script to fetch all theatres and shows for 'The Paradise' in Hyderabad and send a detailed alert to Telegram."""

import asyncio
import json
import logging
import os
import sys
import httpx
from dotenv import load_dotenv

load_dotenv()

from bms_client import BookMyShowClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "8902294335:AAGgGaAevKA-TBM0xSL1E5toEfVFPLuGJyQ")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "8157490632")

FAVOURITES = [
    "PVR: Atrium Gachibowli, Hyderabad",
    "AMB Cinemas: Gachibowli",
    "PVR: Inorbit Mall, Cyberabad",
    "Prasads Multiplex: Hyderabad",
    "PVR: Nexus Mall, Kukatpally",
    "Allu Cinemas: Kokapet"
]

def is_favourite(theatre_name: str) -> bool:
    name_lower = theatre_name.lower()
    for fav in FAVOURITES:
        fav_lower = fav.lower()
        if "atrium" in fav_lower and "atrium" in name_lower:
            return True
        if "amb" in fav_lower and "amb" in name_lower:
            return True
        if "inorbit" in fav_lower and "inorbit" in name_lower:
            return True
        if "prasad" in fav_lower and "prasad" in name_lower:
            return True
        if "nexus" in fav_lower and "nexus" in name_lower:
            return True
        if "kokapet" in fav_lower and "kokapet" in name_lower:
            return True
    return False

def format_avail(code: str) -> str:
    # "1": Available, "2": Fast filling, "3": Almost full / sold out
    if str(code) == "1":
        return "🟢 Available"
    elif str(code) == "2":
        return "🟡 Fast Filling"
    elif str(code) == "3":
        return "🔴 Almost Full / Sold Out"
    return f"ℹ️ Status {code}"

async def main():
    client = BookMyShowClient(city="hyderabad", headless=True)
    await client.initialize()
    
    slug = "the-paradise"
    event_id = "ET00436621"
    movie_url = "https://in.bookmyshow.com/hyderabad/movies/the-paradise/ET00436621"
    
    try:
        dates_to_check = ["20260924"]
        results = {}
        all_dates_found = []

        for d in dates_to_check:
            logger.info(f"Fetching showtimes for date: {d}")
            ds, carousel_dates = await client.fetch_showtimes_for_date(slug, event_id, d)
            results[d] = ds
            if carousel_dates:
                all_dates_found = carousel_dates
            logger.info(f"Date {d}: available={ds.available}, theatres={len(ds.theatres)}")

        # Construct message
        lines = []
        lines.append("🎬 *The Paradise (Hyderabad) — Live Showtimes Report*")
        lines.append(f"🎟️ *BMS Event ID:* `{event_id}`")
        lines.append(f"📅 *Release Date on BMS:* September 24, 2026")
        lines.append(f"🗓️ *Available Dates on BMS:* {', '.join(all_dates_found) if all_dates_found else 'None'}\n")
        
        # Check Sep 23
        ds_23 = results.get("20260923")
        if not ds_23 or not ds_23.available or not ds_23.theatres:
            lines.append("📅 *Date: Wednesday, 23 September 2026*")
            lines.append("❌ *No shows listed yet for Sep 23* (Bookings begin on Sep 24)\n")
        else:
            lines.append("📅 *Date: Wednesday, 23 September 2026*")
            lines.append(f"✅ Found {len(ds_23.theatres)} theatre(s) with shows:\n")
            for code, th in ds_23.theatres.items():
                star = "⭐ " if is_favourite(th.theatre_name) else "🏛️ "
                lines.append(f"{star}*{th.theatre_name}*")
                for s in sorted(th.shows.values(), key=lambda x: x.show_time):
                    attr = f" | {s.attributes}" if s.attributes else ""
                    lines.append(f"   • `{s.show_time}`{attr} ({format_avail(s.avail_status)})")
                lines.append("")

        # Check Sep 24
        ds_24 = results.get("20260924")
        if ds_24 and ds_24.available and ds_24.theatres:
            lines.append("📅 *Date: Thursday, 24 September 2026*")
            lines.append(f"✅ Found *{len(ds_24.theatres)} theatre(s)* exhibiting The Paradise in Hyderabad:\n")
            
            fav_theatres = []
            other_theatres = []

            for code, th in ds_24.theatres.items():
                if is_favourite(th.theatre_name):
                    fav_theatres.append(th)
                else:
                    other_theatres.append(th)

            if fav_theatres:
                lines.append("🌟 *Your Target Favourite Theatres with Shows:*")
                for th in fav_theatres:
                    lines.append(f"⭐ *{th.theatre_name}*")
                    for s in sorted(th.shows.values(), key=lambda x: x.show_time):
                        attr = f" | {s.attributes}" if s.attributes else ""
                        lines.append(f"   • `{s.show_time}`{attr} ({format_avail(s.avail_status)})")
                    lines.append("")

            lines.append("🏛️ *All Exhibiting Theatres in Hyderabad:*")
            for th in ds_24.theatres.values():
                star = "⭐ [FAVOURITE] " if is_favourite(th.theatre_name) else "🏛️ "
                lines.append(f"{star}*{th.theatre_name}*")
                for s in sorted(th.shows.values(), key=lambda x: x.show_time):
                    attr = f" | {s.attributes}" if s.attributes else ""
                    lines.append(f"   • `{s.show_time}`{attr} ({format_avail(s.avail_status)})")
                lines.append("")
        else:
            lines.append("📅 *Date: Thursday, 24 September 2026*")
            lines.append("❌ No theatres listed yet for Sep 24.\n")

        # Target 6 Favourites Summary Status
        lines.append("--------------------------------------")
        lines.append("🎯 *Status of Your 6 Target Theatres:*")
        all_theatres_names_24 = [th.theatre_name for th in (ds_24.theatres.values() if ds_24 else [])]
        for fav in FAVOURITES:
            fav_kw = "nexus" if "nexus" in fav.lower() else ("kokapet" if "kokapet" in fav.lower() else ("atrium" if "atrium" in fav.lower() else ("inorbit" if "inorbit" in fav.lower() else ("amb" if "amb" in fav.lower() else "prasad"))))
            matched = any(is_favourite(tname) and fav_kw in tname.lower() for tname in all_theatres_names_24)
            status_emoji = "✅ TICKETS LIVE" if matched else "⏳ NOT YET RELEASED (Monitoring 24/7)"
            lines.append(f"• *{fav}*: {status_emoji}")

        message_text = "\n".join(lines)
        print("Generated Message:\n", message_text, flush=True)

        # Send Telegram message
        logger.info(f"Sending message to Telegram chat {CHAT_ID}...")
        async with httpx.AsyncClient(timeout=15.0) as http:
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
            payload = {
                "chat_id": CHAT_ID,
                "text": message_text,
                "parse_mode": "Markdown",
                "reply_markup": {
                    "inline_keyboard": [
                        [
                            {"text": "🎟️ Book The Paradise on BMS", "url": movie_url}
                        ]
                    ]
                }
            }
            resp = await http.post(url, json=payload)
            if resp.status_code == 200:
                print("\n>>> TELEGRAM ALERT SENT SUCCESSFULLY (HTTP 200 OK)! <<<", flush=True)
            else:
                logger.warning(f"Markdown send returned {resp.status_code}: {resp.text}")
                # Fallback to plain text if Markdown parse error
                payload.pop("parse_mode", None)
                resp2 = await http.post(url, json=payload)
                print(f"Fallback plain text send status: {resp2.status_code}", flush=True)

    finally:
        try:
            await client.close()
        except Exception:
            pass

if __name__ == "__main__":
    asyncio.run(main())

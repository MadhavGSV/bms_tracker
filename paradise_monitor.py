"""Dedicated, bulletproof BookMyShow monitor for 'The Paradise' in Hyderabad.

Targets:
- Dates: 23 & 24 September 2026
- Theatres (5): PVR Atrium, Allu Cinemas (AAA), AMB Cinemas, PVR Inorbit, Prasads Multiplex
- Formats: ALL Shows (zero screen/sound format restrictions)
- Notifications: Instant Telegram alerts with 1-tap booking button and startup confirmation.
"""

from __future__ import annotations
import asyncio
import os
import random
import sys
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Random interval boundaries (3 to 7 minutes)
DEFAULT_MIN_INTERVAL_SECONDS = 180  # 3 minutes
DEFAULT_MAX_INTERVAL_SECONDS = 420  # 7 minutes

from bms_client import BookMyShowClient
from config import Config
from models import Change, ChangeType, DateState, Showtime, Theatre
from notifier import Notifier
from state_manager import StateManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("paradise_monitor.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("paradise_monitor")

TARGET_MOVIE = "The Paradise"
TARGET_ALT_MOVIE = "Paradise"
TARGET_CITY = "hyderabad"
TARGET_CITY_CODE = "HYD"
TARGET_DATES = ["2026-09-23", "2026-09-24"]
TARGET_THEATRES = [
    "PVR: Atrium Gachibowli, Hyderabad",
    "AAA Cinemas: Ameerpet",
    "AMB Cinemas: Gachibowli",
    "PVR: Inorbit Mall, Cyberabad",
    "Prasads Multiplex: Hyderabad"
]


class ParadiseMonitor:
    """Dedicated orchestrator for monitoring 'The Paradise' on Sep 23 & 24."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        min_interval: int = DEFAULT_MIN_INTERVAL_SECONDS,
        max_interval: int = DEFAULT_MAX_INTERVAL_SECONDS
    ):
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID") or os.getenv("TELEGRAM_ADMIN_CHAT_ID")
        self.min_interval = min_interval
        self.max_interval = max_interval

        # Build clean config
        self.config = Config(
            movie_title=TARGET_MOVIE,
            city=TARGET_CITY,
            city_code=TARGET_CITY_CODE,
            monitored_dates=list(TARGET_DATES),
            theatre_mode="favourites",
            favourite_theatres=list(TARGET_THEATRES),
            format_filters=[],  # ALL SHOWS
            auto_track_new_dates=False,
            check_interval_seconds=self.min_interval,
            telegram_bot_token=self.bot_token,
            telegram_chat_id=self.chat_id,
            headless=True
        )

        self.state_manager = StateManager(filepath=Path("paradise_state.json"))
        self.bms_client = BookMyShowClient(
            city=TARGET_CITY,
            city_code=TARGET_CITY_CODE,
            headless=True
        )
        self.notifier = Notifier(
            bot_token=self.bot_token,
            chat_id=self.chat_id
        )

        self.is_running = True
        self.consecutive_errors = 0
        self.max_error_alert_threshold = 5

    async def send_startup_confirmation(self):
        """Sends a startup message to Telegram confirming credentials and targets."""
        min_mins = self.min_interval // 60
        max_mins = self.max_interval // 60
        msg = (
            "🎬 <b>The Paradise Monitor is Live!</b>\n\n"
            f"📍 <b>City:</b> Hyderabad ({TARGET_CITY_CODE})\n"
            f"📅 <b>Target Dates:</b> 23 & 24 September 2026\n"
            f"⏱️ <b>Check Interval:</b> Random {min_mins}–{max_mins} mins (human-like pacing)\n"
            "🍿 <b>Shows:</b> ALL shows & screen formats\n\n"
            "🏛️ <b>Monitored Theatres (5):</b>\n"
            "• PVR Atrium (Gachibowli)\n"
            "• Allu Cinemas (AAA Ameerpet)\n"
            "• AMB Cinemas (Gachibowli)\n"
            "• PVR Inorbit (Cyberabad)\n"
            "• Prasads Multiplex (Khairatabad)\n\n"
            "✅ <i>I am actively polling BookMyShow. You will receive an instant alert the moment booking opens or shows appear!</i>"
        )
        try:
            logger.info("Sending startup verification notification to Telegram...")
            delivered = await self.notifier.send_raw(msg)
            if delivered:
                logger.info(f"Successfully sent startup verification to Telegram chat {self.chat_id}!")
            else:
                logger.warning("Notification logged to console (check TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID).")
        except Exception as e:
            logger.error(f"Failed to send startup Telegram notification: {e}")

    async def resolve_movie(self) -> Tuple[Optional[str], Optional[str], Optional[str], bool]:
        """
        Attempts to find 'The Paradise' or 'Paradise' on BookMyShow Hyderabad.
        Returns (slug, event_id, direct_url, booking_open).
        """
        # 1. Check primary title
        slug, event_id, direct_url, booking_open = await self.bms_client.resolve_movie_info(TARGET_MOVIE)
        if slug and event_id:
            return slug, event_id, direct_url, booking_open

        # 2. Check alternate title
        slug, event_id, direct_url, booking_open = await self.bms_client.resolve_movie_info(TARGET_ALT_MOVIE)
        if slug and event_id:
            return slug, event_id, direct_url, booking_open

        # 3. Direct URL checks for common slugs
        for test_slug in ["the-paradise", "paradise"]:
            target_url = f"https://in.bookmyshow.com/movies/hyderabad/{test_slug}"
            try:
                html = await self.bms_client.fetch_page_html(target_url)
                if "Book tickets" in html or "book tickets" in html or "EventDetails" in html:
                    import re
                    m = re.search(r"/(ET\d+)", html)
                    ev_id = m.group(1) if m else None
                    is_open = "Book tickets" in html or "book tickets" in html
                    logger.info(f"Resolved via direct URL {target_url}: event_id={ev_id}, open={is_open}")
                    return test_slug, ev_id, target_url, is_open
            except Exception as e:
                logger.debug(f"Direct probe for {test_slug} returned: {e}")

        return None, None, None, False

    async def check_cycle(self) -> List[Change]:
        """Executes a single check cycle for The Paradise."""
        logger.info(f"--- Polling BookMyShow Hyderabad for '{TARGET_MOVIE}' on Sep 23 & 24 ---")
        try:
            slug, event_id, direct_url, booking_open = await self.resolve_movie()

            current_dates: Dict[str, DateState] = {}
            carousel_dates_found: List[str] = []

            if slug and event_id:
                if not booking_open:
                    booking_open = await self.bms_client.check_movie_booking_open(slug, event_id, direct_url)

                for date_str in TARGET_DATES:
                    try:
                        d_state, carousel = await self.bms_client.fetch_showtimes_for_date(
                            movie_slug=slug,
                            event_id=event_id,
                            date_code=date_str
                        )
                        current_dates[date_str] = d_state
                        if carousel and not carousel_dates_found:
                            carousel_dates_found = carousel
                    except Exception as e:
                        logger.error(f"Error fetching showtimes for {date_str}: {e}")
                        current_dates[date_str] = DateState(date_code=date_str, available=False, theatres={})

                    await asyncio.sleep(1.0)
            else:
                logger.info(f"'{TARGET_MOVIE}' showtimes page is not yet active on BookMyShow Hyderabad.")

            # Detect changes against previous state
            changes = self.state_manager.detect_changes(
                current_dates=current_dates,
                current_booking_open=booking_open,
                current_available_dates=carousel_dates_found,
                config=self.config,
                movie_title=TARGET_MOVIE
            )

            if changes:
                logger.info(f"🚨 FOUND {len(changes)} CHANGE(S)! Delivering Telegram alerts...")
                for change in changes:
                    await self.notifier.send_change(change)
                    await asyncio.sleep(0.5)
            else:
                logger.info(f"Status normal: No new shows or ticket releases detected in this check.")

            self.consecutive_errors = 0
            return changes

        except Exception as e:
            self.consecutive_errors += 1
            logger.error(f"Error during check cycle (consecutive: {self.consecutive_errors}): {e}")
            if self.consecutive_errors == self.max_error_alert_threshold:
                await self.notifier.send_alert(
                    "Monitor Error Alert",
                    f"The Paradise monitor encountered {self.consecutive_errors} consecutive errors.\n\nLatest Error: {e}"
                )
            return []

    async def run(self, run_once: bool = False):
        """Starts monitoring loop."""
        logger.info(f"Starting Paradise Monitor for {TARGET_MOVIE}...")
        self.state_manager.load()
        if not self.state_manager.filepath.exists():
            self.state_manager.is_first_run = False
        await self.bms_client.initialize()
        await self.send_startup_confirmation()

        try:
            while self.is_running:
                await self.check_cycle()
                if run_once:
                    break
                sleep_seconds = random.randint(self.min_interval, self.max_interval)
                sleep_mins = round(sleep_seconds / 60, 1)
                logger.info(f"Human pacing: sleeping for {sleep_seconds}s (~{sleep_mins} mins) before next check...")
                await asyncio.sleep(sleep_seconds)
        finally:
            await self.bms_client.close()
            logger.info("Paradise Monitor shut down cleanly.")


async def main():
    import argparse
    parser = argparse.ArgumentParser(description="Paradise Movie Monitor for Hyderabad")
    parser.add_argument("--once", action="store_true", help="Run a single check cycle and exit")
    parser.add_argument("--min-interval", type=int, default=DEFAULT_MIN_INTERVAL_SECONDS, help="Minimum check interval in seconds (default: 180 = 3 mins)")
    parser.add_argument("--max-interval", type=int, default=DEFAULT_MAX_INTERVAL_SECONDS, help="Maximum check interval in seconds (default: 420 = 7 mins)")
    args = parser.parse_args()

    monitor = ParadiseMonitor(min_interval=args.min_interval, max_interval=args.max_interval)
    await monitor.run(run_once=args.once)


if __name__ == "__main__":
    asyncio.run(main())


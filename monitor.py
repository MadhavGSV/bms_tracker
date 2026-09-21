"""Monitor orchestrator for BookMyShow."""

from __future__ import annotations
import asyncio
from datetime import datetime
import json
import logging
from typing import Dict, List, Optional

from bms_client import BookMyShowClient
from config import Config
from models import Change, DateState
from notifier import Notifier
from state_manager import StateManager
from telegram_bot import MonitorTelegramBot

logger = logging.getLogger("bms_monitor.monitor")


class BookMyShowMonitor:
    """Coordinates scraping, change detection, and alert delivery."""

    def __init__(self, config: Config):
        self.config = config
        self.state_manager = StateManager()
        self.bms_client = BookMyShowClient(
            city=config.city,
            city_code=config.city_code,
            headless=config.headless
        )
        self.notifier = Notifier(
            bot_token=config.telegram_bot_token,
            chat_id=config.telegram_chat_id or config.admin_chat_id,
            allowed_chat_ids=config.allowed_chat_ids
        )
        self.bot = MonitorTelegramBot(config=config, monitor=self)
        self.is_running: bool = True
        self._stop_event = asyncio.Event()
        self.consecutive_errors: int = 0
        self.max_error_alert_threshold: int = 5

    async def initialize(self):
        """Prepares state and initializes scraper client."""
        self.state_manager.load()
        await self.bms_client.initialize()

    async def run_check_cycle(self) -> List[Change]:
        """Executes a single check cycle across all monitored dates."""
        logger.info(f"--- Starting check cycle for '{self.config.movie_title}' in {self.config.city.title()} ---")
        try:
            # 1. Resolve movie information & booking open state
            slug, event_id, direct_url, booking_open = await self.bms_client.resolve_movie_info(
                movie_title=self.config.movie_title,
                movie_url=self.config.movie_url
            )

            # If movie has an event ID, check booking open status
            if event_id and not booking_open:
                booking_open = await self.bms_client.check_movie_booking_open(
                    movie_slug=slug,
                    event_id=event_id,
                    movie_url=direct_url
                )

            current_dates: Dict[str, DateState] = {}
            all_carousel_dates: List[str] = []

            # 2. If movie is found on BookMyShow and has an event ID, check showtimes
            if slug and event_id:
                today_str = datetime.now().strftime("%Y-%m-%d")
                valid_dates = [d for d in self.config.monitored_dates if d >= today_str]
                if len(valid_dates) < len(self.config.monitored_dates):
                    pruned = set(self.config.monitored_dates) - set(valid_dates)
                    logger.info(f"Auto-pruned expired past date(s): {pruned}")
                    self.config.monitored_dates = valid_dates
                    self.config.save()

                # If user specified exact dates, only check those; otherwise check today (+ auto-track open carousel dates)
                dates_to_check = list(valid_dates) if valid_dates else [today_str]

                for date_str in dates_to_check:
                    try:
                        date_state, carousel_dates = await self.bms_client.fetch_showtimes_for_date(
                            movie_slug=slug,
                            event_id=event_id,
                            date_code=date_str
                        )
                        current_dates[date_str] = date_state
                        if carousel_dates and not all_carousel_dates:
                            all_carousel_dates = carousel_dates
                    except Exception as e:
                        logger.error(f"Error fetching showtimes for date {date_str}: {e}")
                        current_dates[date_str] = DateState(date_code=date_str, available=False, theatres={})

                    # Human pacing between date fetches to avoid rate limits
                    await asyncio.sleep(1.5)

                # Auto-track newly opened dates on BMS if user did not lock down specific dates
                if self.config.auto_track_new_dates and all_carousel_dates and not valid_dates:
                    new_dates_to_fetch = []
                    for cd in all_carousel_dates:
                        if len(cd) == 8 and cd.isdigit():
                            formatted_d = f"{cd[:4]}-{cd[4:6]}-{cd[6:]}"
                            if formatted_d != today_str and formatted_d not in current_dates:
                                new_dates_to_fetch.append(formatted_d)

                    if new_dates_to_fetch:
                        logger.info(f"Auto-tracking newly opened dates on BMS: {new_dates_to_fetch}")
                        for nd in new_dates_to_fetch:
                            try:
                                d_state, _ = await self.bms_client.fetch_showtimes_for_date(
                                    movie_slug=slug,
                                    event_id=event_id,
                                    date_code=nd
                                )
                                current_dates[nd] = d_state
                            except Exception as e:
                                logger.error(f"Error fetching showtimes for new date {nd}: {e}")
                            await asyncio.sleep(1.5)
            else:
                logger.info(f"Movie '{self.config.movie_title}' is not yet active or event ID not assigned on BookMyShow.")

            # 3. Diff and detect changes
            now_str = datetime.now().strftime("%I:%M %p on %d %b %Y")
            self.state_manager.last_checked = now_str

            changes = self.state_manager.detect_changes(
                current_dates=current_dates,
                current_booking_open=booking_open,
                current_available_dates=all_carousel_dates,
                config=self.config,
                movie_title=self.config.movie_title
            )

            # 4. Deliver notifications
            if changes:
                logger.info(f"Detected {len(changes)} relevant change(s). Delivering notifications...")
                for change in changes:
                    await self.notifier.send_change(change)
                    await asyncio.sleep(0.5)  # Telegram API rate limiting
            else:
                logger.info("No new changes detected in this cycle.")

            # 5. Export clean human-readable summary file
            self.export_shows_summary()

            # Reset error count on successful check
            self.consecutive_errors = 0
            return changes

        except Exception as e:
            self.consecutive_errors += 1
            logger.error(f"Check cycle encountered an error (consecutive failures: {self.consecutive_errors}): {e}")

            if self.consecutive_errors == self.max_error_alert_threshold:
                await self.notifier.send_alert(
                    "Monitoring Alert",
                    f"BookMyShow monitoring has failed {self.consecutive_errors} consecutive times.\n\nError: {e}"
                )
            raise

    def export_shows_summary(self, filepath: str = "current_shows.json"):
        """Exports an easy-to-read JSON summary of all retrieved theatres and showtimes."""
        try:
            summary = {
                "movie_title": self.config.movie_title,
                "city": self.config.city.title(),
                "last_checked": self.state_manager.last_checked,
                "booking_open": self.state_manager.booking_open,
                "available_dates_on_bms": self.state_manager.available_dates,
                "dates": {}
            }
            for date_str, ds in self.state_manager.dates.items():
                date_entry = {
                    "available": ds.available,
                    "total_theatres": len(ds.theatres),
                    "theatres": {}
                }
                for t_code, th in ds.theatres.items():
                    shows_list = [
                        {
                            "time": s.show_time,
                            "attributes": s.attributes,
                            "status_code": s.avail_status,
                            "booking_link": s.booking_link
                        }
                        for s in sorted(th.shows.values(), key=lambda x: x.show_time)
                    ]
                    date_entry["theatres"][th.theatre_name] = {
                        "theatre_code": th.theatre_code,
                        "total_shows": len(shows_list),
                        "shows": shows_list
                    }
                summary["dates"][date_str] = date_entry

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2)
            logger.info(f"Saved human-readable shows summary to {filepath}")

            # Automatically learn and update theatre format profiles
            try:
                from theatre_profiler import theatre_profiler
                theatre_profiler.update_from_shows_summary(Path(filepath))
            except Exception:
                pass
        except Exception as e:
            logger.warning(f"Could not export {filepath}: {e}")

    async def start(self):
        """Starts monitoring loop and Telegram bot polling."""
        await self.initialize()

        # Build Telegram bot
        bot_app = self.bot.build_application()
        if bot_app:
            logger.info("Starting Telegram bot in background...")
            await bot_app.initialize()
            await bot_app.start()
            await bot_app.updater.start_polling(drop_pending_updates=True)

        logger.info(f"Monitor started. Check interval: {self.config.check_interval_seconds} seconds.")

        # Send live notification to Telegram confirming that cloud monitoring is active
        theatre_list = "\n".join([f"• {t}" for t in self.config.favourite_theatres])
        dates_display = ", ".join(self.config.monitored_dates) if self.config.monitored_dates else "All Available Dates"
        startup_msg = (
            "🚀 <b>Cloud Monitor Updated & Live!</b>\n\n"
            f"🎬 <b>Movie:</b> {self.config.movie_title}\n"
            f"📍 <b>City:</b> {self.config.city.title()} ({self.config.city_code})\n"
            f"📅 <b>Target Dates:</b> {dates_display}\n"
            f"🍿 <b>Formats:</b> ALL SHOWS (Zero filters)\n"
            f"⏱️ <b>Check Interval:</b> Random 3–7 mins (human-like pacing)\n\n"
            f"🏛️ <b>Monitored Theatres ({len(self.config.favourite_theatres)}):</b>\n"
            f"{theatre_list}\n\n"
            "✅ <i>Actively polling BookMyShow on Oracle Cloud. You will receive an instant alert the second tickets drop or shows are added!</i>"
        )
        try:
            await self.notifier.send_raw(startup_msg)
        except Exception as e:
            logger.warning(f"Could not send cloud startup notification: {e}")

        import random
        try:
            while not self._stop_event.is_set():
                if self.is_running:
                    try:
                        await self.run_check_cycle()
                    except Exception as e:
                        logger.warning(f"Handled check cycle exception: {e}")

                # Human-like random interval between 180s (3m) and 420s (7m)
                jittered_interval = random.randint(180, 420)
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=float(jittered_interval)
                    )
                except asyncio.TimeoutError:
                    pass
        finally:
            if bot_app:
                try:
                    await bot_app.updater.stop()
                    await bot_app.stop()
                    await bot_app.shutdown()
                except Exception:
                    pass
            await self.bms_client.close()
            logger.info("BookMyShow Monitor shut down.")

    def stop(self):
        """Stops the monitoring loop."""
        self.is_running = False
        self._stop_event.set()


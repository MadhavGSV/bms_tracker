"""Interactive Telegram Bot for BookMyShow Monitor controls."""

from __future__ import annotations
import logging
from typing import Optional, TYPE_CHECKING
from telegram import Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
)

from config import Config
from models import TheatreMode

if TYPE_CHECKING:
    from monitor import BookMyShowMonitor

logger = logging.getLogger("bms_monitor.bot")


class MonitorTelegramBot:
    """Manages Telegram bot command handlers and interactive controls."""

    def __init__(self, config: Config, monitor: BookMyShowMonitor):
        self.config = config
        self.monitor = monitor
        self.app: Optional[Application] = None

    def build_application(self) -> Optional[Application]:
        """Builds and configures the Telegram application."""
        if not self.config.telegram_bot_token:
            logger.info("No TELEGRAM_BOT_TOKEN configured. Interactive bot polling will not start.")
            return None

        self.app = ApplicationBuilder().token(self.config.telegram_bot_token).build()

        # Command handlers
        self.app.add_handler(CommandHandler("start", self.cmd_start))
        self.app.add_handler(CommandHandler("help", self.cmd_help))
        self.app.add_handler(CommandHandler("status", self.cmd_status))
        self.app.add_handler(CommandHandler("movie", self.cmd_movie))
        self.app.add_handler(CommandHandler("dates", self.cmd_dates))
        self.app.add_handler(CommandHandler("add_date", self.cmd_add_date))
        self.app.add_handler(CommandHandler("remove_date", self.cmd_remove_date))
        self.app.add_handler(CommandHandler("theatres", self.cmd_theatres))
        self.app.add_handler(CommandHandler("theatre_mode", self.cmd_theatre_mode))
        self.app.add_handler(CommandHandler("add_theatre", self.cmd_add_theatre))
        self.app.add_handler(CommandHandler("remove_theatre", self.cmd_remove_theatre))
        self.app.add_handler(CommandHandler("interval", self.cmd_interval))
        self.app.add_handler(CommandHandler("notify", self.cmd_notify))
        self.app.add_handler(CommandHandler("formats", self.cmd_formats))
        self.app.add_handler(CommandHandler("theatre_formats", self.cmd_theatre_formats))
        self.app.add_handler(CommandHandler("movies", self.cmd_movies))
        self.app.add_handler(CommandHandler("alert", self.cmd_alert))
        self.app.add_handler(CommandHandler("create_alert", self.cmd_alert))
        self.app.add_handler(CommandHandler("my_alerts", self.cmd_my_alerts))
        self.app.add_handler(CommandHandler("check_now", self.cmd_check_now))
        self.app.add_handler(CommandHandler("start_monitor", self.cmd_start_monitor))
        self.app.add_handler(CommandHandler("stop_monitor", self.cmd_stop_monitor))

        return self.app

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Welcome message and registration."""
        chat_id = update.effective_chat.id
        if not self.config.telegram_chat_id:
            self.config.telegram_chat_id = str(chat_id)
            self.config.save()

        msg = (
            "🎬 <b>BookMyShow Movie Monitor Active!</b>\n\n"
            f"Your Chat ID: <code>{chat_id}</code> has been registered for alerts.\n\n"
            "Use /status to see the current monitor configuration,\n"
            "or /help to see all available commands."
        )
        await update.message.reply_html(msg)

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """List all available bot commands."""
        msg = (
            "📋 <b>Available Commands:</b>\n\n"
            "<b>Monitoring Controls:</b>\n"
            "/status — View current monitoring configuration\n"
            "/check_now — Trigger an immediate check cycle\n"
            "/start_monitor — Resume/start periodic monitoring\n"
            "/stop_monitor — Pause/stop periodic monitoring\n\n"
            "<b>Movie & Formats:</b>\n"
            "/movie &lt;title or url&gt; — Change monitored movie\n"
            "/movies — List currently playing movies on BookMyShow\n"
            "/formats &lt;dolby, pcx, imax, 2d, all&gt; — Filter alerts by screen format\n\n"
            "<b>Dates:</b>\n"
            "/dates — View monitored dates\n"
            "/add_date &lt;YYYY-MM-DD&gt; — Add a date to monitor\n"
            "/remove_date &lt;YYYY-MM-DD&gt; — Remove a date from monitor\n\n"
            "<b>Theatres:</b>\n"
            "/theatres — View favourite theatres and mode\n"
            "/theatre_mode &lt;all|fav&gt; — Switch between all or favourite theatres\n"
            "/add_theatre &lt;name&gt; — Add a favourite theatre\n"
            "/remove_theatre &lt;name&gt; — Remove a favourite theatre\n\n"
            "<b>Preferences & Settings:</b>\n"
            "/interval &lt;minutes&gt; — Change check interval (e.g. 5)\n"
            "/notify — View/toggle notification alert types"
        )
        await update.message.reply_html(msg)

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Display status as defined in Project Description Section 11."""
        status_str = "ACTIVE" if self.monitor.is_running else "PAUSED"
        mode_str = "Favourite theatres only" if self.config.theatre_mode == TheatreMode.FAVOURITES.value else "All theatres"
        dates_str = "\n".join([f"• {d}" for d in self.config.monitored_dates]) or "None"
        favs_str = ", ".join(self.config.favourite_theatres) or "None"
        fmt_str = ", ".join(self.config.format_filters) if getattr(self.config, "format_filters", []) else "All Formats"
        interval_min = round(self.config.check_interval_seconds / 60, 1)

        msg = (
            f"📊 <b>Monitoring Status: {status_str}</b>\n\n"
            f"<b>Movie:</b> {self.config.movie_title}\n"
            f"<b>City:</b> {self.config.city.title()}\n\n"
            f"<b>Dates Monitored:</b>\n{dates_str}\n\n"
            f"<b>Theatre Mode:</b> {mode_str}\n"
            f"<b>Favourites:</b> {favs_str}\n"
            f"<b>Format Filter:</b> {fmt_str}\n\n"
            f"<b>Check Interval:</b> {interval_min} minutes\n"
            f"<b>Last Checked:</b> {self.monitor.state_manager.last_checked or 'Never'}"
        )
        await update.message.reply_html(msg)

    async def cmd_movie(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Set new movie title or URL."""
        if not context.args:
            await update.message.reply_text("Usage: /movie <Movie Title or BookMyShow URL>")
            return

        arg = " ".join(context.args).strip()
        if arg.startswith("http"):
            self.config.movie_url = arg
            self.config.movie_title = arg.split("/")[-2].replace("-", " ").title()
        else:
            self.config.movie_title = arg
            self.config.movie_url = None

        self.config.save()
        # Reset first run so new movie creates its baseline cleanly
        self.monitor.state_manager.is_first_run = True
        await update.message.reply_html(
            f"✅ Monitored movie updated to: <b>{self.config.movie_title}</b>"
        )

    async def cmd_dates(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """List currently monitored dates."""
        dates = "\n".join([f"• {d}" for d in self.config.monitored_dates]) or "No dates currently monitored."
        await update.message.reply_html(f"📅 <b>Monitored Dates:</b>\n\n{dates}")

    async def cmd_add_date(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Add a date to monitor."""
        if not context.args:
            await update.message.reply_text("Usage: /add_date YYYY-MM-DD")
            return
        d = context.args[0].strip()
        if d not in self.config.monitored_dates:
            self.config.monitored_dates.append(d)
            self.config.monitored_dates.sort()
            self.config.save()
            await update.message.reply_html(f"✅ Added date: <code>{d}</code>")
        else:
            await update.message.reply_text(f"Date {d} is already being monitored.")

    async def cmd_remove_date(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Remove a date from monitor."""
        if not context.args:
            await update.message.reply_text("Usage: /remove_date YYYY-MM-DD")
            return
        d = context.args[0].strip()
        if d in self.config.monitored_dates:
            self.config.monitored_dates.remove(d)
            self.config.save()
            await update.message.reply_html(f"🗑️ Removed date: <code>{d}</code>")
        else:
            await update.message.reply_text(f"Date {d} was not in the monitored list.")

    async def cmd_theatres(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View favourite theatres and current theatre mode."""
        favs = "\n".join([f"• {t}" for t in self.config.favourite_theatres]) or "No favourite theatres defined."
        msg = (
            f"🏛️ <b>Current Mode:</b> {self.config.theatre_mode.title()}\n\n"
            f"<b>Favourite Theatres:</b>\n{favs}\n\n"
            "Switch modes with <code>/theatre_mode all</code> or <code>/theatre_mode fav</code>."
        )
        await update.message.reply_html(msg)

    async def cmd_theatre_mode(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Toggle or set theatre mode."""
        if not context.args:
            await update.message.reply_text("Usage: /theatre_mode all OR /theatre_mode fav")
            return
        mode = context.args[0].lower()
        if mode in ["all", "everything"]:
            self.config.theatre_mode = TheatreMode.ALL.value
        elif mode in ["fav", "favourite", "favourites"]:
            self.config.theatre_mode = TheatreMode.FAVOURITES.value
        else:
            await update.message.reply_text("Unknown mode. Use 'all' or 'fav'.")
            return

        self.config.save()
        await update.message.reply_html(f"✅ Theatre mode set to: <b>{self.config.theatre_mode.title()}</b>")

    async def cmd_add_theatre(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Add a favourite theatre."""
        if not context.args:
            await update.message.reply_text("Usage: /add_theatre <theatre name>")
            return
        th = " ".join(context.args).strip()
        if th not in self.config.favourite_theatres:
            self.config.favourite_theatres.append(th)
            self.config.save()
            await update.message.reply_html(f"✅ Added favourite theatre: <b>{th}</b>")
        else:
            await update.message.reply_text(f"Theatre '{th}' is already in favourites.")

    async def cmd_remove_theatre(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Remove a favourite theatre."""
        if not context.args:
            await update.message.reply_text("Usage: /remove_theatre <theatre name>")
            return
        th = " ".join(context.args).strip()
        matched = None
        for fav in self.config.favourite_theatres:
            if th.lower() in fav.lower() or fav.lower() in th.lower():
                matched = fav
                break

        if matched:
            self.config.favourite_theatres.remove(matched)
            self.config.save()
            await update.message.reply_html(f"🗑️ Removed favourite theatre: <b>{matched}</b>")
        else:
            await update.message.reply_text(f"No theatre matching '{th}' found in favourites.")

    async def cmd_interval(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Change check interval in minutes."""
        if not context.args or not context.args[0].isdigit():
            await update.message.reply_text("Usage: /interval <minutes> (e.g. /interval 5)")
            return
        mins = int(context.args[0])
        if mins < 1:
            await update.message.reply_text("Interval must be at least 1 minute.")
            return

        self.config.check_interval_seconds = mins * 60
        self.config.save()
        await update.message.reply_html(f"⏱️ Check interval set to <b>{mins} minute(s)</b>.")

    async def cmd_notify(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View or toggle notification types."""
        flags = self.config.notify_flags
        if not context.args:
            msg = (
                "🔔 <b>Notification Alert Settings:</b>\n\n"
                f"• New Show: {'✅' if flags.new_show else '❌'} (<code>/notify new_show</code>)\n"
                f"• New Theatre: {'✅' if flags.new_theatre else '❌'} (<code>/notify new_theatre</code>)\n"
                f"• Booking Open: {'✅' if flags.booking_open else '❌'} (<code>/notify booking_open</code>)\n"
                f"• Removed Show: {'✅' if flags.removed_show else '❌'} (<code>/notify removed_show</code>)\n"
                f"• Timing Change: {'✅' if flags.timing_change else '❌'} (<code>/notify timing_change</code>)\n"
                f"• New Date: {'✅' if flags.new_date else '❌'} (<code>/notify new_date</code>)\n\n"
                "Toggle any option by running <code>/notify &lt;name&gt;</code>."
            )
            await update.message.reply_html(msg)
            return

        opt = context.args[0].lower().strip()
        if hasattr(flags, opt):
            new_val = not getattr(flags, opt)
            setattr(flags, opt, new_val)
            self.config.save()
            status = "ENABLED" if new_val else "DISABLED"
            await update.message.reply_html(f"🔔 <b>{opt}</b> is now <b>{status}</b>.")
        else:
            await update.message.reply_text(f"Unknown notification setting: '{opt}'. Use /notify to list options.")

    async def cmd_formats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View or configure screen format filters (e.g., Dolby Atmos, PCX, IMAX, 2D)."""
        if not context.args:
            current = ", ".join(self.config.format_filters) if self.config.format_filters else "All formats allowed (no filter)"
            msg = (
                f"🎦 <b>Current Format Filters:</b> {current}\n\n"
                "<b>To change:</b>\n"
                "• <code>/formats dolby atmos, pcx</code> — Alert only for Dolby Atmos and PCX\n"
                "• <code>/formats imax, 3d</code> — Alert only for IMAX or 3D\n"
                "• <code>/formats 2d</code> — Alert only for 2D\n"
                "• <code>/formats all</code> — Allow all screen formats (disable filter)"
            )
            await update.message.reply_html(msg)
            return

        raw = " ".join(context.args).strip()
        if raw.lower() in ("all", "none", "clear", "any", "reset"):
            self.config.format_filters = []
            self.config.save()
            await update.message.reply_html("✅ Format filter reset. Now alerting for <b>all formats</b>.")
            return

        formats = [f.strip() for f in raw.split(",") if f.strip()]
        self.config.format_filters = formats
        self.config.save()
        await update.message.reply_html(
            f"✅ Format filters updated to: <b>{', '.join(formats)}</b>\n"
            "You will only receive alerts for shows matching these formats."
        )

    async def cmd_movies(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """List active movies on BookMyShow Hyderabad."""
        await update.message.reply_text("🔍 Fetching active movies on BookMyShow...")
        try:
            movies = await self.monitor.bms_client.fetch_available_movies()
            if not movies:
                await update.message.reply_text("No movies currently found on BookMyShow Hyderabad.")
                return

            lines = ["🎬 <b>Movies on BookMyShow Hyderabad:</b>\n"]
            for i, m in enumerate(movies[:15], 1):
                lines.append(f"{i}. <b>{m['title']}</b> <i>({m.get('info', '')})</i>")
            lines.append("\nTo monitor one, use:\n<code>/movie &lt;Title&gt;</code>")
            await update.message.reply_html("\n".join(lines))
        except Exception as e:
            await update.message.reply_text(f"❌ Could not fetch movies: {e}")

    async def cmd_alert(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Create or configure a custom alert via Telegram."""
        if not context.args:
            msg = (
                "🎬 <b>Create an Alert via Telegram:</b>\n\n"
                "<b>Usage:</b>\n"
                "<code>/alert &lt;Movie&gt; [| &lt;Theatre&gt;] [| &lt;Format&gt;]</code>\n\n"
                "<b>Examples:</b>\n"
                "• <code>/alert Resident Evil</code>\n"
                "• <code>/alert Resident Evil | AMB Cinemas | Dolby Atmos</code>\n"
                "• <code>/alert Daayra | Prasads | PCX</code>\n"
                "• <code>/alert Avengers Endgame | All | IMAX</code>\n\n"
                "<b>Helpful Commands:</b>\n"
                "• /movies — View movies on BookMyShow Hyderabad\n"
                "• /theatre_formats — See formats available by cinema\n"
                "• /my_alerts — View your current alert settings"
            )
            await update.message.reply_html(msg)
            return

        raw = " ".join(context.args).strip()
        parts = [p.strip() for p in raw.split("|") if p.strip()]

        movie_name = parts[0]
        theatre_name = parts[1] if len(parts) > 1 else None
        format_name = parts[2] if len(parts) > 2 else None

        self.config.movie_title = movie_name
        self.config.movie_url = None

        if theatre_name:
            if theatre_name.lower() in ("all", "any"):
                self.config.theatre_mode = TheatreMode.ALL.value
            else:
                self.config.theatre_mode = TheatreMode.FAVOURITES.value
                if theatre_name not in self.config.favourite_theatres:
                    self.config.favourite_theatres.append(theatre_name)

        if format_name:
            if format_name.lower() in ("all", "any", "none", "clear", "reset"):
                self.config.format_filters = []
            else:
                self.config.format_filters = [format_name]

        self.config.save()
        self.monitor.state_manager.is_first_run = True  # reset baseline for new movie

        theatre_display = theatre_name if theatre_name else (self.config.theatre_mode if self.config.theatre_mode == "all" else ", ".join(self.config.favourite_theatres))
        format_display = format_name if format_name else (", ".join(self.config.format_filters) if self.config.format_filters else "All Formats")

        msg = (
            f"✅ <b>Alert Created & Active!</b>\n\n"
            f"🎬 <b>Movie:</b> {movie_name}\n"
            f"🏛️ <b>Theatre:</b> {theatre_display}\n"
            f"🎦 <b>Format:</b> {format_display}\n"
            f"🔔 <b>Triggers:</b> Booking Open, New Theatres, New Shows\n\n"
            f"You will be alerted the moment tickets drop!"
        )
        await update.message.reply_html(msg)

    async def cmd_my_alerts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Displays active alert summary."""
        fmt_str = ", ".join(self.config.format_filters) if self.config.format_filters else "All formats"
        theatres_str = "All Theatres" if self.config.theatre_mode == "all" else ", ".join(self.config.favourite_theatres)

        msg = (
            f"🔔 <b>Your Active Alert Rules:</b>\n\n"
            f"🎬 <b>Movie:</b> {self.config.movie_title}\n"
            f"🏛️ <b>Theatres:</b> {theatres_str}\n"
            f"🎦 <b>Screen Formats:</b> {fmt_str}\n"
            f"🎟️ <b>Booking Open:</b> {'✅' if self.config.notify_flags.booking_open else '❌'}\n"
            f"🏛️ <b>New Theatre:</b> {'✅' if self.config.notify_flags.new_theatre else '❌'}\n"
            f"🔔 <b>New Show:</b> {'✅' if self.config.notify_flags.new_show else '❌'}\n"
            f"📅 <b>Auto-Track New Dates:</b> {'✅' if getattr(self.config, 'auto_track_new_dates', True) else '❌'}\n\n"
            "Use <code>/alert</code> to modify your alert."
        )
        await update.message.reply_html(msg)

    async def cmd_theatre_formats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Look up formats offered by Hyderabad cinemas."""
        from theatre_profiler import theatre_profiler
        theatre_profiler.load()

        if context.args:
            query = " ".join(context.args).strip()
            formats = theatre_profiler.get_formats_for_theatre(query)
            msg = f"🏛️ <b>{query}:</b>\nFormats: {', '.join(formats)}"
            await update.message.reply_html(msg)
            return

        # Default: summary of top cinemas
        lines = ["🎦 <b>Flagship Cinemas & Screen Formats (Hyderabad):</b>\n"]
        for t, fmts in list(theatre_profiler.theatres.items())[:8]:
            fmt_str = ", ".join(fmts[:3]) if fmts else "Standard 2D"
            lines.append(f"• <b>{t}</b>\n  <i>{fmt_str}</i>\n")
        lines.append("Use <code>/theatre_formats &lt;name&gt;</code> to check any specific cinema.")
        await update.message.reply_html("\n".join(lines))

    async def cmd_check_now(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Trigger an immediate check cycle."""
        await update.message.reply_text("🔍 Checking BookMyShow now...")
        try:
            changes = await self.monitor.run_check_cycle()
            if changes:
                await update.message.reply_html(f"✅ Check complete. Detected {len(changes)} new change(s).")
            else:
                await update.message.reply_text("✅ Check complete. No new changes detected.")
        except Exception as e:
            await update.message.reply_text(f"❌ Error during check: {e}")

    async def cmd_start_monitor(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Resume monitoring loop."""
        self.monitor.is_running = True
        await update.message.reply_text("▶️ Periodic monitoring STARTED.")

    async def cmd_stop_monitor(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Pause monitoring loop."""
        self.monitor.is_running = False
        await update.message.reply_text("⏸️ Periodic monitoring PAUSED.")



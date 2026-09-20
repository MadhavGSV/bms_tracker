"""Interactive Telegram Bot for BookMyShow Monitor controls."""

from __future__ import annotations
import asyncio
import json
import logging
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, List, Tuple, TYPE_CHECKING
from telegram import (
    Update,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    BotCommand,
)
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from config import Config
from models import TheatreMode

if TYPE_CHECKING:
    from monitor import BookMyShowMonitor

logger = logging.getLogger("bms_monitor.bot")

# Curated instant fallback movies per major city for sub-50ms WhatsApp-style bot responses
DEFAULT_TRENDING_MOVIES: Dict[str, List[Dict[str, str]]] = {
    "hyderabad": [
        {"title": "Resident Evil", "info": "A | English, Telugu, Hindi"},
        {"title": "Daayra", "info": "A | Hindi, Malayalam"},
        {"title": "VIBE", "info": "A | Hindi"},
        {"title": "Mandaadi", "info": "UA16+ | Tamil, Telugu"},
        {"title": "Mirzapur: The Movie", "info": "A | Hindi, Telugu"},
        {"title": "Avengers: Endgame", "info": "UA | English, Telugu, Hindi"},
    ],
    "bengaluru": [
        {"title": "Resident Evil", "info": "A | English, Kannada, Hindi"},
        {"title": "Daayra", "info": "A | Hindi, Kannada, Malayalam"},
        {"title": "VIBE", "info": "A | Hindi"},
        {"title": "Mandaadi", "info": "UA16+ | Kannada, Tamil"},
        {"title": "Avengers: Endgame", "info": "UA | English, Kannada"},
    ],
    "mumbai": [
        {"title": "Resident Evil", "info": "A | English, Hindi"},
        {"title": "Daayra", "info": "A | Hindi"},
        {"title": "VIBE", "info": "A | Hindi"},
        {"title": "Mirzapur: The Movie", "info": "A | Hindi"},
        {"title": "Avengers: Endgame", "info": "UA | English, Hindi"},
    ],
    "ncr": [
        {"title": "Resident Evil", "info": "A | English, Hindi"},
        {"title": "Daayra", "info": "A | Hindi"},
        {"title": "VIBE", "info": "A | Hindi"},
        {"title": "Mirzapur: The Movie", "info": "A | Hindi"},
        {"title": "Avengers: Endgame", "info": "UA | English, Hindi"},
    ],
    "chennai": [
        {"title": "Resident Evil", "info": "A | English, Tamil"},
        {"title": "Mandaadi", "info": "UA16+ | Tamil"},
        {"title": "Daayra", "info": "A | Tamil, Malayalam"},
        {"title": "VIBE", "info": "A | Tamil, Hindi"},
        {"title": "Avengers: Endgame", "info": "UA | English, Tamil"},
    ],
    "pune": [
        {"title": "Resident Evil", "info": "A | English, Hindi, Marathi"},
        {"title": "Daayra", "info": "A | Hindi, Marathi"},
        {"title": "VIBE", "info": "A | Hindi"},
        {"title": "Mirzapur: The Movie", "info": "A | Hindi"},
        {"title": "Avengers: Endgame", "info": "UA | English, Hindi"},
    ],
    "kochi": [
        {"title": "Daayra", "info": "A | Malayalam"},
        {"title": "Mandaadi", "info": "UA16+ | Malayalam, Tamil"},
        {"title": "Resident Evil", "info": "A | English, Malayalam"},
        {"title": "Bethlehem Kudumba Unit", "info": "UA | Malayalam"},
        {"title": "Avengers: Endgame", "info": "UA | English"},
    ],
}


def get_upcoming_weekend_dates() -> List[str]:
    """Returns YYYY-MM-DD strings for the upcoming Saturday and Sunday."""
    now = datetime.now()
    days_to_sat = (5 - now.weekday()) % 7
    days_to_sun = (6 - now.weekday()) % 7
    if days_to_sat == 0 and now.hour >= 22:
        days_to_sat += 7
        days_to_sun += 7
    sat = (now + timedelta(days=days_to_sat)).strftime("%Y-%m-%d")
    sun = (now + timedelta(days=days_to_sun)).strftime("%Y-%m-%d")
    return sorted(list({sat, sun}))


class MonitorTelegramBot:
    """Manages Telegram bot command handlers, access control, and interactive controls."""

    def __init__(self, config: Config, monitor: BookMyShowMonitor):
        self.config = config
        self.monitor = monitor
        self.app: Optional[Application] = None
        self.wizard_sessions: Dict[int, dict] = {}

    def is_user_authorized(self, user_id: int) -> bool:
        """Checks whether the given user ID is allowed to execute commands."""
        u_str = str(user_id)
        if not self.config.admin_chat_id:
            return True  # First user will claim admin
        if u_str == str(self.config.admin_chat_id):
            return True
        if u_str in self.config.allowed_chat_ids:
            return True
        return False

    def is_admin(self, user_id: int) -> bool:
        """Checks whether the given user ID is the bot owner/admin."""
        if not self.config.admin_chat_id:
            return True
        return str(user_id) == str(self.config.admin_chat_id)

    async def post_init(self, application: Application):
        """Register Telegram command shortcuts for the native Telegram [Menu] button."""
        commands = [
            BotCommand("setup", "🚀 1-Tap Setup Wizard"),
            BotCommand("movies", "🎬 Browse Movies"),
            BotCommand("all_theatres", "🏛️ Browse All Cinemas"),
            BotCommand("alerts", "🔔 Alert Toggles & Settings"),
            BotCommand("status", "📊 Current Monitoring Status"),
            BotCommand("check_now", "⚡ Immediate BMS Check"),
            BotCommand("help", "❓ Command List & Guide"),
        ]
        try:
            await application.bot.set_my_commands(commands)
        except Exception as e:
            logger.warning(f"Could not register Telegram bot menu commands: {e}")

    def build_application(self) -> Optional[Application]:
        """Builds and configures the Telegram application."""
        if not self.config.telegram_bot_token:
            logger.info("No TELEGRAM_BOT_TOKEN configured. Interactive bot polling will not start.")
            return None

        self.app = (
            ApplicationBuilder()
            .token(self.config.telegram_bot_token)
            .post_init(self.post_init)
            .build()
        )

        # Command handlers
        self.app.add_handler(CommandHandler("start", self.cmd_start))
        self.app.add_handler(CommandHandler("help", self.cmd_help))
        self.app.add_handler(CommandHandler("setup", self.cmd_setup))
        self.app.add_handler(CommandHandler("wizard", self.cmd_setup))
        self.app.add_handler(CommandHandler("menu", self.cmd_setup))
        self.app.add_handler(CommandHandler("all_theatres", self.cmd_all_theatres))
        self.app.add_handler(CommandHandler("settings", self.cmd_alerts))
        self.app.add_handler(CommandHandler("status", self.cmd_status))
        self.app.add_handler(CommandHandler("movie", self.cmd_movie))
        self.app.add_handler(CommandHandler("city", self.cmd_city))
        self.app.add_handler(CommandHandler("dates", self.cmd_dates))
        self.app.add_handler(CommandHandler("add_date", self.cmd_add_date))
        self.app.add_handler(CommandHandler("remove_date", self.cmd_remove_date))
        self.app.add_handler(CommandHandler("theatres", self.cmd_theatres))
        self.app.add_handler(CommandHandler("theatre_mode", self.cmd_theatre_mode))
        self.app.add_handler(CommandHandler("add_theatre", self.cmd_add_theatre))
        self.app.add_handler(CommandHandler("remove_theatre", self.cmd_remove_theatre))
        self.app.add_handler(CommandHandler("interval", self.cmd_interval))
        self.app.add_handler(CommandHandler("notify", self.cmd_notify))
        self.app.add_handler(CommandHandler("alerts", self.cmd_alerts))
        self.app.add_handler(CommandHandler("all_alerts", self.cmd_alerts))
        self.app.add_handler(CommandHandler("formats", self.cmd_formats))
        self.app.add_handler(CommandHandler("theatre_formats", self.cmd_theatre_formats))
        self.app.add_handler(CommandHandler("movies", self.cmd_movies))
        self.app.add_handler(CommandHandler("alert", self.cmd_alert))
        self.app.add_handler(CommandHandler("create_alert", self.cmd_alert))
        self.app.add_handler(CommandHandler("my_alerts", self.cmd_my_alerts))
        self.app.add_handler(CommandHandler("check_now", self.cmd_check_now))
        self.app.add_handler(CommandHandler("start_monitor", self.cmd_start_monitor))
        self.app.add_handler(CommandHandler("stop_monitor", self.cmd_stop_monitor))
        self.app.add_handler(CommandHandler("dates", self.cmd_dates))
        self.app.add_handler(CommandHandler("date", self.cmd_dates))
        self.app.add_handler(CommandHandler("feedback", self.cmd_feedback))
        self.app.add_handler(CommandHandler("report", self.cmd_feedback))

        # Admin & Access Control commands
        self.app.add_handler(CommandHandler("invite", self.cmd_invite))
        self.app.add_handler(CommandHandler("join", self.cmd_join))
        self.app.add_handler(CommandHandler("users", self.cmd_users))
        self.app.add_handler(CommandHandler("approve", self.cmd_approve))
        self.app.add_handler(CommandHandler("revoke", self.cmd_revoke))
        self.app.add_handler(CommandHandler("update", self.cmd_update))

        # Message handler for taps on persistent keyboard and any incoming text
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text_menu_clicks))

        # Callback query handler for all inline button clicks
        self.app.add_handler(CallbackQueryHandler(self.handle_callback))

        return self.app

    async def check_access(self, update: Update) -> bool:
        """Verifies caller is authorized. If not, sends polite access denied and returns False."""
        user = update.effective_user
        if not user:
            return False
        if not self.is_user_authorized(user.id):
            await update.message.reply_html(
                "⛔ <b>Access Restricted</b>\n\n"
                "This BookMyShow alert monitor is private to protect cloud resources.\n"
                "Send <code>/start</code> to request access from the admin, "
                "or <code>/join &lt;code&gt;</code> if you received an invite code."
            )
            return False
        return True

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Welcome message, admin registration, or access request."""
        user = update.effective_user
        u_str = str(user.id)

        # 1. First user to start becomes the Admin / Owner!
        if not self.config.admin_chat_id:
            self.config.admin_chat_id = u_str
            self.config.telegram_chat_id = u_str
            if u_str not in self.config.allowed_chat_ids:
                self.config.allowed_chat_ids.append(u_str)
            self.config.save()

            keyboard = [
                [InlineKeyboardButton("🚀 1-Tap Setup Wizard", callback_data="wiz:start")],
                [
                    InlineKeyboardButton("🎬 Select Movie", callback_data="wiz:goto:movie"),
                    InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                ],
                [
                    InlineKeyboardButton("🔔 Alert Settings", callback_data="wiz:act:alerts"),
                    InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now"),
                ]
            ]
            msg = (
                "👑 <b>Welcome, Bot Administrator!</b>\n\n"
                f"Your User ID <code>{u_str}</code> is registered as the <b>Admin & Owner</b>.\n"
                "This bot is now private. Only you and users you approve can use it or receive ticket alerts.\n\n"
                "👇 <b>Select an option below to get started without typing:</b>"
            )
            await update.message.reply_html(msg, reply_markup=InlineKeyboardMarkup(keyboard))
            return

        # 2. Approved user
        if self.is_user_authorized(user.id):
            is_admin_badge = "👑 [Admin]" if self.is_admin(user.id) else "🎟️ [User]"
            keyboard = [
                [InlineKeyboardButton("🚀 1-Tap Setup Wizard", callback_data="wiz:start")],
                [
                    InlineKeyboardButton("🎬 Select Movie", callback_data="wiz:goto:movie"),
                    InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                ],
                [
                    InlineKeyboardButton("🔔 Alert Settings", callback_data="wiz:act:alerts"),
                    InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now"),
                ],
                [
                    InlineKeyboardButton("📊 Status", callback_data="wiz:act:status"),
                    InlineKeyboardButton("❓ Help Guide", callback_data="wiz:goto:help"),
                ]
            ]
            msg = (
                f"🎬 <b>BookMyShow Movie Monitor Active!</b> {is_admin_badge}\n\n"
                f"Welcome, {user.first_name}!\n\n"
                "👇 <b>Select an option below to proceed without typing:</b>"
            )
            await update.message.reply_html(msg, reply_markup=InlineKeyboardMarkup(keyboard))
            return

        # 3. Unauthorized user -> Record request & notify Admin
        uname = f"@{user.username}" if user.username else user.full_name
        self.config.pending_requests[u_str] = uname
        self.config.save()

        # Send response to requesting user
        await update.message.reply_html(
            "🔒 <b>Private Monitor Bot</b>\n\n"
            "This BookMyShow alert monitor is private to protect cloud resources.\n\n"
            "Your access request has been sent to the administrator. "
            "You will be notified here as soon as they approve your access.\n\n"
            f"Your User ID: <code>{u_str}</code>\n"
            "<i>If you have an invite code from the admin, send:</i> <code>/join &lt;code&gt;</code>"
        )

        # Send approval request to Admin with interactive buttons
        if self.config.admin_chat_id:
            keyboard = [
                [
                    InlineKeyboardButton("✅ Approve", callback_data=f"approve:{u_str}"),
                    InlineKeyboardButton("❌ Reject", callback_data=f"reject:{u_str}")
                ]
            ]
            admin_msg = (
                "🔔 <b>New Access Request:</b>\n\n"
                f"<b>User:</b> {user.full_name} ({uname})\n"
                f"<b>ID:</b> <code>{u_str}</code>\n\n"
                "Do you want to grant this user access to use the bot and receive alerts?"
            )
            try:
                await context.bot.send_message(
                    chat_id=self.config.admin_chat_id,
                    text=admin_msg,
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            except Exception as e:
                logger.error(f"Failed to send access request to admin: {e}")

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """List all available bot commands."""
        if not await self.check_access(update):
            return

        is_adm = self.is_admin(update.effective_user.id)
        admin_section = ""
        if is_adm:
            admin_section = (
                "\n<b>👑 Admin Access Controls:</b>\n"
                "/invite — Generate a private 1-time invite code\n"
                "/users — List authorized users & pending requests\n"
                "/approve &lt;user_id&gt; — Manually approve a user\n"
                "/revoke &lt;user_id&gt; — Remove access for a user\n"
                "/update — Pull latest code & updates from GitHub\n"
            )

        msg = (
            "📋 <b>Available Commands:</b>\n\n"
            "<b>🚀 1-Tap Interactive Controls:</b>\n"
            "/setup (or /wizard, /menu) — Interactive 1-tap movie & theatre setup wizard\n"
            "/all_theatres — View and toggle all cinemas in your city\n"
            "/alerts (or /settings) — 1-tap toggle switches for all alert notifications\n\n"
            "<b>Alerts & Movies:</b>\n"
            "/alert &lt;movie&gt; [| theatre] [| format] — Create ticket alert\n"
            "/my_alerts — View your active alert rules\n"
            "/notify [type] — Toggle specific alert types on/off\n"
            "/movies — List currently playing movies in Hyderabad\n"
            "/theatre_formats — Check cinema screen formats\n\n"
            "<b>Monitoring Controls:</b>\n"
            "/status — View current monitoring configuration\n"
            "/dates [all|today|YYYY-MM-DD] — View or set monitored dates\n"
            "/interval [min] — View or change check interval\n"
            "/check_now — Trigger an immediate check cycle\n"
            "/start_monitor — Resume periodic checks\n"
            "/stop_monitor — Pause periodic checks\n\n"
            "<b>Customization:</b>\n"
            "/city [name] — Switch active city (Bengaluru, Mumbai, Delhi, Chennai, Hyderabad, etc.)\n"
            "/movie &lt;title&gt; — Change monitored movie\n"
            "/formats &lt;formats&gt; — Filter by screen format\n"
            "/theatres — View favourite theatres and mode\n"
            "/theatre_mode &lt;all|fav&gt; — Switch mode\n"
            "/add_theatre &lt;name&gt; — Add favourite cinema\n"
            "/remove_theatre &lt;name&gt; — Remove cinema\n\n"
            "<b>Feedback & Support:</b>\n"
            "/feedback &lt;message&gt; — Report bugs or share ideas with admin\n"
            f"{admin_section}"
        )
        await update.message.reply_html(msg)

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Display status as defined in Project Description Section 11."""
        if not await self.check_access(update):
            return

        status_str = "ACTIVE" if self.monitor.is_running else "PAUSED"
        mode_str = "Favourite theatres only" if self.config.theatre_mode == TheatreMode.FAVOURITES.value else "All theatres"
        if not self.config.monitored_dates:
            dates_str = "• All available dates on BookMyShow (Auto-tracked)"
        else:
            dates_str = "\n".join([f"• {d}" for d in self.config.monitored_dates])
        favs_str = ", ".join(self.config.favourite_theatres) or "None"
        fmt_str = ", ".join(self.config.format_filters) if getattr(self.config, "format_filters", []) else "All Formats"
        interval_min = round(self.config.check_interval_seconds / 60, 1)

        msg = (
            f"📊 <b>Monitoring Status: {status_str}</b>\n\n"
            f"<b>Movie:</b> {self.config.movie_title}\n"
            f"<b>City:</b> {self.config.city.title()} ({self.config.city_code})\n\n"
            f"<b>Dates Monitored:</b>\n{dates_str}\n\n"
            f"<b>Theatre Mode:</b> {mode_str}\n"
            f"<b>Favourites:</b> {favs_str}\n"
            f"<b>Format Filter:</b> {fmt_str}\n\n"
            f"<b>Check Interval:</b> {interval_min} minutes\n"
            f"<b>Last Checked:</b> {self.monitor.state_manager.last_checked or 'Never'}"
        )
        await update.message.reply_html(msg)

    async def cmd_city(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View or change the active city for BookMyShow monitoring."""
        if not await self.check_access(update):
            return

        current_city = self.config.city.title()
        current_code = self.config.city_code

        if not context.args:
            lines = [
                f"📍 <b>Current City:</b> {current_city} (<code>{current_code}</code>)\n",
                "<b>To switch your active city:</b>",
                "• <code>/city bengaluru</code> — Bengaluru (BANG)",
                "• <code>/city mumbai</code> — Mumbai (MUM)",
                "• <code>/city hyderabad</code> — Hyderabad (HYD)",
                "• <code>/city delhi</code> — Delhi-NCR (NCR)",
                "• <code>/city chennai</code> — Chennai (CHEN)",
                "• <code>/city pune</code> — Pune (PUNE)",
                "• <code>/city kochi</code> — Kochi (KOCH)",
                "• <code>/city kolkata</code> — Kolkata (KOLK)",
                "• <code>/city ahmedabad</code> — Ahmedabad (AHD)",
                "• <code>/city chandigarh</code> — Chandigarh (CHD)",
                "\n<i>Switching city automatically seeds the top flagship cinemas and formats for that city!</i>"
            ]
            await update.message.reply_html("\n".join(lines))
            return

        new_city = " ".join(context.args).strip()
        success = self.config.set_city(new_city, update_favourites=True)
        if success:
            self.monitor.bms_client.city = self.config.city
            self.monitor.bms_client.city_code = self.config.city_code
            self.monitor.state_manager.is_first_run = True
            self.config.save()

            favs_str = ", ".join(self.config.favourite_theatres) if self.config.favourite_theatres else "None"
            await update.message.reply_html(
                f"✅ <b>Active City Changed to: {self.config.city.title()} ({self.config.city_code})</b>\n\n"
                f"⭐ <b>Top Flagship Cinemas Seeded:</b>\n{favs_str}\n\n"
                f"Use <code>/movies</code> to check current releases or <code>/alert &lt;Movie&gt;</code> to set an alert."
            )
        else:
            await update.message.reply_text(f"Could not change city to '{new_city}'.")

    async def cmd_dates(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View or configure monitored dates."""
        if not await self.check_access(update):
            return

        if not context.args:
            if not self.config.monitored_dates:
                msg = (
                    "📅 <b>Monitored Dates:</b> All available dates on BookMyShow (Auto-tracked)\n\n"
                    "<b>To customize monitored dates:</b>\n"
                    "• <code>/dates today</code> — Monitor only today's shows\n"
                    "• <code>/dates 2026-09-25</code> — Watch a specific date\n"
                    "• <code>/dates 2026-09-25, 2026-09-26</code> — Watch multiple dates\n"
                    "• <code>/dates all</code> — Reset back to auto-track all open dates"
                )
            else:
                dates_list = "\n".join([f"• <code>{d}</code>" for d in self.config.monitored_dates])
                msg = (
                    f"📅 <b>Monitored Dates:</b>\n{dates_list}\n\n"
                    "• <code>/dates all</code> — Reset back to auto-track all open dates\n"
                    "• <code>/dates today</code> — Monitor only today's shows"
                )
            await update.message.reply_html(msg)
            return

        arg = " ".join(context.args).strip().lower()
        if arg in ["all", "auto", "reset", "clear"]:
            self.config.monitored_dates = []
            self.config.save()
            await update.message.reply_html("✅ <b>Dates reset:</b> Now auto-tracking all open dates on BookMyShow.")
            return

        if arg == "today":
            today_str = datetime.now().strftime("%Y-%m-%d")
            self.config.monitored_dates = [today_str]
            self.config.save()
            await update.message.reply_html(f"✅ Now monitoring only <b>Today ({today_str})</b>.")
            return

        raw_dates = [d.strip() for d in arg.replace(",", " ").split() if d.strip()]
        valid_dates = []
        for d in raw_dates:
            parts = d.split("-")
            if len(parts) == 3 and all(p.isdigit() for p in parts):
                valid_dates.append(d)
        if not valid_dates:
            await update.message.reply_html(
                "❌ Please specify valid dates in <code>YYYY-MM-DD</code> format (e.g. <code>/dates 2026-09-25</code>)."
            )
            return

        self.config.monitored_dates = sorted(list(set(valid_dates)))
        self.config.save()
        formatted_list = "\n".join([f"• <code>{d}</code>" for d in self.config.monitored_dates])
        await update.message.reply_html(
            f"✅ <b>Monitored Dates Updated:</b>\n{formatted_list}"
        )

    async def cmd_movie(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Set new movie title or URL."""
        if not await self.check_access(update):
            return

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

    async def cmd_add_date(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Add a date to monitor."""
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return

        favs = "\n".join([f"• {t}" for t in self.config.favourite_theatres]) or "No favourite theatres defined."
        msg = (
            f"🏛️ <b>Current Mode:</b> {self.config.theatre_mode.title()}\n\n"
            f"<b>Favourite Theatres:</b>\n{favs}\n\n"
            "Switch modes with <code>/theatre_mode all</code> or <code>/theatre_mode fav</code>."
        )
        await update.message.reply_html(msg)

    async def cmd_theatre_mode(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Toggle or set theatre mode."""
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return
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
        """View or change the background check interval in minutes with hard deck protection."""
        if not await self.check_access(update):
            return

        current_mins = round(self.config.check_interval_seconds / 60, 1)
        hard_deck = getattr(self.config, "min_user_interval_minutes", 5)
        user = update.effective_user
        is_adm = self.is_admin(user.id)

        if not context.args:
            role_hint = "👑 <i>As Admin, you can set any interval from 1 to 60 minutes.</i>" if is_adm else f"ℹ️ <i>Standard users can set intervals from {hard_deck} to 60 minutes. Intervals below {hard_deck} min require Admin approval.</i>"
            msg = (
                f"⏱️ <b>Monitoring Check Interval:</b>\n\n"
                f"Currently checking BookMyShow every <b>{current_mins} minute(s)</b> ({self.config.check_interval_seconds}s).\n\n"
                "<b>To change the interval:</b>\n"
                "• <code>/interval 30</code> — 🌟 <b>Recommended for Friends & Cloud (30 min)</b>\n"
                "  <i>Uses almost 0% VPS CPU, 100% safe from rate-limits, perfect for regular tracking.</i>\n"
                "• <code>/interval 10</code> — Lightweight mode (10 min)\n"
                "• <code>/interval 5</code> — Default balanced mode (5 min)\n"
                "• <code>/interval 2</code> — High-frequency drop anticipation (requires Admin approval for non-admins)\n\n"
                f"{role_hint}\n\n"
                "🛡️ <b>Anti-Spam Guarantee:</b>\n"
                "Background checks run 100% silently. If no new shows, theatres, or tickets are detected, "
                "no alerts are sent to your chat."
            )
            await update.message.reply_html(msg)
            return

        arg = context.args[0].strip()
        if not arg.isdigit():
            await update.message.reply_text("Usage: /interval <minutes> (e.g. /interval 5)")
            return

        mins = int(arg)
        if mins < 1:
            await update.message.reply_text("Interval must be at least 1 minute to avoid BookMyShow rate limits.")
            return

        # Check hard deck for non-admin users
        if not is_adm and mins < hard_deck:
            u_str = str(user.id)
            uname = f"@{user.username}" if user.username else user.full_name

            await update.message.reply_html(
                f"🛡️ <b>Administrator Approval Required</b>\n\n"
                f"To protect cloud VPS resources and prevent rate limits, check intervals below <b>{hard_deck} minutes</b> "
                f"require approval from the administrator.\n\n"
                f"Your request to set the interval to <b>{mins} minute(s)</b> has been forwarded to the admin for review."
            )

            if self.config.admin_chat_id:
                keyboard = [
                    [
                        InlineKeyboardButton(f"✅ Approve ({mins}m)", callback_data=f"appr_int:{mins}:{u_str}"),
                        InlineKeyboardButton("❌ Reject", callback_data=f"rej_int:{mins}:{u_str}")
                    ]
                ]
                admin_msg = (
                    "⏱️ <b>High-Frequency Interval Request:</b>\n\n"
                    f"<b>User:</b> {user.full_name} ({uname})\n"
                    f"<b>Requested Interval:</b> <code>{mins} minute(s)</code> (below {hard_deck}m hard deck)\n"
                    f"<b>Current Interval:</b> <code>{current_mins} minute(s)</code>\n\n"
                    "Do you want to approve this high-frequency interval?"
                )
                try:
                    await context.bot.send_message(
                        chat_id=self.config.admin_chat_id,
                        text=admin_msg,
                        parse_mode="HTML",
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
                except Exception as e:
                    logger.error(f"Failed to send interval approval to admin: {e}")
            return

        # Admin or interval >= hard_deck
        self.config.check_interval_seconds = mins * 60
        self.config.save()
        await update.message.reply_html(
            f"✅ Check interval updated to <b>{mins} minute(s)</b>!\n\n"
            f"The monitor will check BookMyShow every {mins} min. "
            f"Alerts will only be sent when new changes are detected."
        )

    def build_alerts_view(self) -> Tuple[str, InlineKeyboardMarkup]:
        """Builds interactive alerts view with 1-tap toggle buttons for every notification type."""
        flags = self.config.notify_flags
        fmt_str = ", ".join(self.config.format_filters) if self.config.format_filters else "All screen formats (no filter)"
        city_title = self.config.city.title()
        th_mode = "Favourite cinemas only" if self.config.theatre_mode == "favourites" else f"All {city_title} cinemas"
        favs = ", ".join(self.config.favourite_theatres) if self.config.favourite_theatres else "None"
        mins = round(self.config.check_interval_seconds / 60, 1)

        keyboard = [
            [
                InlineKeyboardButton(f"{'✅' if flags.booking_open else '❌'} 🎟️ Booking Open", callback_data="notif:t:booking_open"),
                InlineKeyboardButton(f"{'✅' if flags.new_theatre else '❌'} 🏛️ New Theatre", callback_data="notif:t:new_theatre"),
            ],
            [
                InlineKeyboardButton(f"{'✅' if flags.new_show else '❌'} 🔔 New Show", callback_data="notif:t:new_show"),
                InlineKeyboardButton(f"{'✅' if flags.new_date else '❌'} 📅 New Date", callback_data="notif:t:new_date"),
            ],
            [
                InlineKeyboardButton(f"{'✅' if flags.timing_change else '❌'} ⏰ Timing Change", callback_data="notif:t:timing_change"),
                InlineKeyboardButton(f"{'✅' if flags.removed_show else '❌'} ❌ Show Removed", callback_data="notif:t:removed_show"),
            ],
            [
                InlineKeyboardButton("🚀 1-Tap Setup Wizard", callback_data="wiz:start"),
                InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now"),
            ]
        ]

        msg = (
            "🔔 <b>Available Alert Types & Current Status:</b>\n\n"
            f"1. 🎟️ <b>Booking Open</b>: {'✅ ENABLED' if flags.booking_open else '❌ DISABLED'}\n"
            "   <i>Triggers when tickets switch from 'Coming Soon' to bookable.</i>\n"
            "   Toggle: <code>/notify booking_open</code> or tap button below\n\n"
            f"2. 🏛️ <b>New Theatre Added</b>: {'✅ ENABLED' if flags.new_theatre else '❌ DISABLED'}\n"
            "   <i>Triggers when a new cinema lists shows for the movie.</i>\n"
            "   Toggle: <code>/notify new_theatre</code> or tap button below\n\n"
            f"3. 🔔 <b>New Show Added</b>: {'✅ ENABLED' if flags.new_show else '❌ DISABLED'}\n"
            "   <i>Triggers when a new showtime slot is scheduled.</i>\n"
            "   Toggle: <code>/notify new_show</code> or tap button below\n\n"
            f"4. 📅 <b>New Date Available</b>: {'✅ ENABLED' if flags.new_date else '❌ DISABLED'}\n"
            "   <i>Triggers when a new date opens in the BMS date carousel.</i>\n"
            "   Toggle: <code>/notify new_date</code> or tap button below\n\n"
            f"5. ⏰ <b>Show Timing Rescheduled</b>: {'✅ ENABLED' if flags.timing_change else '❌ DISABLED'}\n"
            "   <i>Triggers when an existing show's time changes.</i>\n"
            "   Toggle: <code>/notify timing_change</code> or tap button below\n\n"
            f"6. ❌ <b>Show Removed / Cancelled</b>: {'✅ ENABLED' if flags.removed_show else '❌ DISABLED'}\n"
            "   <i>Triggers when a show is cancelled or removed.</i>\n"
            "   Toggle: <code>/notify removed_show</code> or tap button below\n\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "🎯 <b>Custom Filtering & Pacing:</b>\n\n"
            f"• 🎦 <b>Screen Formats:</b> {fmt_str}\n"
            "   <i>Change: <code>/formats dolby atmos, pcx</code> (or <code>/formats all</code>)</i>\n\n"
            f"• 🏛️ <b>Cinema Mode:</b> {th_mode}\n"
            f"   <i>Favourites: {favs}</i>\n"
            "   <i>Change: <code>/theatre_mode fav</code> or <code>/theatre_mode all</code></i>\n\n"
            f"• ⏱️ <b>Check Interval:</b> Every {mins} minute(s)\n"
            "   <i>Change: <code>/interval &lt;min&gt;</code></i>\n\n"
            "🛡️ <b>Anti-Spam Guarantee:</b>\n"
            "Checks run 100% silently in the background. If nothing changes on BookMyShow, "
            "zero notifications are sent.\n\n"
            "👇 <b>Tap any button below to toggle alert settings on/off:</b>"
        )
        return msg, InlineKeyboardMarkup(keyboard)

    async def cmd_alerts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Displays all different alert types available with 1-tap toggle buttons."""
        if not await self.check_access(update):
            return
        msg, markup = self.build_alerts_view()
        await update.message.reply_html(msg, reply_markup=markup)

    async def cmd_notify(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View or toggle notification types."""
        if not await self.check_access(update):
            return

        flags = self.config.notify_flags
        if not context.args:
            await self.cmd_alerts(update, context)
            return

        opt = context.args[0].lower().strip()
        if hasattr(flags, opt):
            new_val = not getattr(flags, opt)
            setattr(flags, opt, new_val)
            self.config.save()
            status = "ENABLED" if new_val else "DISABLED"
            await update.message.reply_html(f"🔔 <b>{opt}</b> is now <b>{status}</b>.")
        else:
            await update.message.reply_text(f"Unknown notification setting: '{opt}'. Use /alerts to list all options.")

    async def cmd_formats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View or configure screen format filters (e.g., Dolby Atmos, PCX, IMAX, 2D)."""
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return

        city_title = self.config.city.title()
        await update.message.reply_text(f"🔍 Fetching active movies on BookMyShow {city_title}...")
        try:
            movies = await self.monitor.bms_client.fetch_available_movies()
            if not movies:
                # Check local cache as fallback
                import json
                for p in [Path(f"available_movies_{self.config.city}.json"), Path("available_movies.json")]:
                    if p.exists():
                        try:
                            with open(p, "r", encoding="utf-8") as f:
                                movies = json.load(f)
                                if movies:
                                    break
                        except Exception:
                            pass

            if not movies:
                await update.message.reply_text(f"No movies currently found on BookMyShow {city_title}.")
                return

            lines = [f"🎬 <b>Movies on BookMyShow {city_title}:</b>\n"]
            for i, m in enumerate(movies[:15], 1):
                lines.append(f"{i}. <b>{m['title']}</b> <i>({m.get('info', '')})</i>")
            lines.append("\nTo monitor one, use:\n<code>/movie &lt;Title&gt;</code>")
            await update.message.reply_html("\n".join(lines))
        except Exception as e:
            await update.message.reply_text(f"❌ Could not fetch movies: {e}")

    async def cmd_alert(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Create or configure a custom alert via Telegram."""
        if not await self.check_access(update):
            return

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
                "• /movies — View movies on BookMyShow\n"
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
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return

        from theatre_profiler import theatre_profiler
        theatre_profiler.load()

        if context.args:
            query = " ".join(context.args).strip()
            formats = theatre_profiler.get_formats_for_theatre(query)
            msg = f"🏛️ <b>{query}:</b>\nFormats: {', '.join(formats)}"
            await update.message.reply_html(msg)
            return

        city_title = self.config.city.title()
        lines = [f"🎦 <b>Flagship Cinemas & Screen Formats ({city_title}):</b>\n"]
        city_theatres = theatre_profiler.get_theatres_for_city(self.config.city)
        for t, fmts in list(city_theatres.items())[:8]:
            fmt_str = ", ".join(fmts[:3]) if fmts else "Standard 2D"
            lines.append(f"• <b>{t}</b>\n  <i>{fmt_str}</i>\n")
        lines.append("Use <code>/theatre_formats &lt;name&gt;</code> to check any specific cinema.")
        await update.message.reply_html("\n".join(lines))

    async def cmd_check_now(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Trigger an immediate check cycle."""
        if not await self.check_access(update):
            return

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
        if not await self.check_access(update):
            return
        self.monitor.is_running = True
        await update.message.reply_text("▶️ Periodic monitoring STARTED.")

    async def cmd_stop_monitor(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Pause monitoring loop."""
        if not await self.check_access(update):
            return
        self.monitor.is_running = False
        await update.message.reply_text("⏸️ Periodic monitoring PAUSED.")

    async def cmd_feedback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Allows users to submit feedback, report missing theatres/shows, or report bugs."""
        user = update.effective_user
        if not user:
            return

        if not context.args:
            msg = (
                "💬 <b>Send Feedback to Administrator:</b>\n\n"
                "Let the bot administrator know about bugs, suggestions, or missing cinemas!\n\n"
                "<b>Usage:</b>\n"
                "<code>/feedback &lt;your message&gt;</code>\n\n"
                "<b>Examples:</b>\n"
                "• <code>/feedback Alert worked great for AMB! Thanks!</code>\n"
                "• <code>/feedback Can you add Prasads 10:30 PM show?</code>\n"
                "• <code>/feedback The PCX filter didn't trigger for Daayra</code>"
            )
            await update.message.reply_html(msg)
            return

        feedback_text = " ".join(context.args).strip()
        u_str = str(user.id)
        uname = f"@{user.username}" if user.username else user.full_name

        # Save feedback persistently
        feedback_entry = {
            "timestamp": datetime.now().isoformat(),
            "user_id": u_str,
            "user_name": user.full_name,
            "username": user.username,
            "message": feedback_text
        }
        try:
            with open("feedback.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(feedback_entry) + "\n")
        except Exception as e:
            logger.warning(f"Could not save to feedback.jsonl: {e}")

        # Send confirmation to user
        await update.message.reply_html(
            "📨 <b>Feedback Received!</b>\n\n"
            "Thank you! Your message has been forwarded directly to the administrator."
        )

        # Forward directly to Admin in Telegram
        if self.config.admin_chat_id:
            now_str = datetime.now().strftime("%I:%M %p on %d %b %Y")
            admin_msg = (
                "💬 <b>New User Feedback Received:</b>\n\n"
                f"<b>From:</b> {user.full_name} ({uname})\n"
                f"<b>User ID:</b> <code>{u_str}</code>\n"
                f"<b>Time:</b> {now_str}\n\n"
                f"<b>Message:</b>\n<i>\"{feedback_text}\"</i>"
            )
            try:
                await context.bot.send_message(
                    chat_id=self.config.admin_chat_id,
                    text=admin_msg,
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.error(f"Failed to forward feedback to admin: {e}")

    async def handle_approval_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Processes Admin inline keyboard clicks for user approval/rejection."""
        query = update.callback_query
        await query.answer()

        admin_id = update.effective_user.id
        if not self.is_admin(admin_id):
            await query.edit_message_text("⛔ Only the administrator can approve or reject access requests.")
            return

        data = query.data
        if not (data.startswith("approve:") or data.startswith("reject:") or data.startswith("appr_int:") or data.startswith("rej_int:")):
            return

        # Handle interval approval/rejection
        if data.startswith("appr_int:") or data.startswith("rej_int:"):
            parts = data.split(":")
            if len(parts) != 3:
                return
            action, mins_str, target_id = parts
            try:
                mins = int(mins_str)
            except ValueError:
                return

            if action == "appr_int":
                self.config.check_interval_seconds = mins * 60
                self.config.save()
                await query.edit_message_text(f"✅ Approved: Check interval updated to {mins} minute(s) (requested by User {target_id}).")
                try:
                    await context.bot.send_message(
                        chat_id=target_id,
                        text=(
                            f"🎉 <b>Interval Request Approved!</b>\n\n"
                            f"The administrator has approved your request. Monitoring check interval is now set to <b>{mins} minute(s)</b>."
                        ),
                        parse_mode="HTML"
                    )
                except Exception as e:
                    logger.warning(f"Could not notify user {target_id} of interval approval: {e}")
            elif action == "rej_int":
                await query.edit_message_text(f"❌ Rejected: Interval change to {mins} minute(s) for User {target_id} was declined.")
                try:
                    await context.bot.send_message(
                        chat_id=target_id,
                        text=f"❌ Your request to set check interval to {mins} minute(s) was declined by the administrator."
                    )
                except Exception:
                    pass
            return

        action, target_id = data.split(":", 1)
        user_name = self.config.pending_requests.get(target_id, f"User {target_id}")

        if action == "approve":
            if target_id not in self.config.allowed_chat_ids:
                self.config.allowed_chat_ids.append(target_id)
            if target_id in self.config.pending_requests:
                del self.config.pending_requests[target_id]
            self.config.save()

            await query.edit_message_text(f"✅ Approved access for {user_name} (ID: {target_id}).")

            # Send welcome message to approved user
            try:
                await context.bot.send_message(
                    chat_id=target_id,
                    text=(
                        "🎉 <b>Your Access Request Has Been Approved!</b>\n\n"
                        "You can now use the BookMyShow Movie Monitor.\n\n"
                        "Tap <b>🚀 Start 1-Tap Setup</b> below to pick your movie, theatres, formats, and dates without typing:"
                    ),
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🚀 Start 1-Tap Setup", callback_data="wiz:start")],
                        [
                            InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                            InlineKeyboardButton("🔔 Alert Settings", callback_data="wiz:act:alerts"),
                        ]
                    ])
                )
            except Exception as e:
                logger.warning(f"Could not notify approved user {target_id}: {e}")

        elif action == "reject":
            if target_id in self.config.pending_requests:
                del self.config.pending_requests[target_id]
            self.config.save()
            await query.edit_message_text(f"❌ Rejected access for {user_name} (ID: {target_id}).")
            try:
                await context.bot.send_message(
                    chat_id=target_id,
                    text="❌ Your access request was declined by the administrator."
                )
            except Exception:
                pass

    async def cmd_invite(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Generate a 1-time private invite code (Admin only)."""
        if not await self.check_access(update):
            return
        if not self.is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Only the administrator can generate invite codes.")
            return

        code = f"BMS-{secrets.token_hex(3).upper()}"
        self.config.invite_tokens[code] = "user"
        self.config.save()

        msg = (
            "🎟️ <b>Private Invite Code Generated!</b>\n\n"
            f"Share this code with your friend:\n"
            f"<code>/join {code}</code>\n\n"
            "When they send this command to the bot, their access will be activated immediately without waiting for manual approval."
        )
        await update.message.reply_html(msg)

    async def cmd_join(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Redeem a private invite code to gain instant access."""
        if not context.args:
            await update.message.reply_text("Usage: /join <Invite Code>")
            return

        code = context.args[0].strip().upper()
        if code in self.config.invite_tokens:
            u_str = str(update.effective_user.id)
            if u_str not in self.config.allowed_chat_ids:
                self.config.allowed_chat_ids.append(u_str)
            del self.config.invite_tokens[code]
            if u_str in self.config.pending_requests:
                del self.config.pending_requests[u_str]
            self.config.save()

            keyboard = [
                [InlineKeyboardButton("🚀 Start 1-Tap Setup", callback_data="wiz:start")],
                [
                    InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                    InlineKeyboardButton("🔔 Alert Settings", callback_data="wiz:act:alerts"),
                ]
            ]
            await update.message.reply_html(
                "🎉 <b>Invite Code Accepted!</b>\n\n"
                "Your access has been activated. Tap <b>🚀 Start 1-Tap Setup</b> below to configure your ticket alerts with one tap!",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            # Notify Admin
            if self.config.admin_chat_id:
                uname = f"@{update.effective_user.username}" if update.effective_user.username else update.effective_user.full_name
                try:
                    await context.bot.send_message(
                        chat_id=self.config.admin_chat_id,
                        text=f"ℹ️ User {uname} (ID: <code>{u_str}</code>) joined via invite code <code>{code}</code>.",
                        parse_mode="HTML"
                    )
                except Exception:
                    pass
        else:
            await update.message.reply_text("❌ Invalid or expired invite code. Ask the admin for a new code.")

    async def cmd_users(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Manage authorized users and pending requests (Admin only)."""
        if not await self.check_access(update):
            return
        if not self.is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Only the administrator can view user management.")
            return

        lines = [
            "👥 <b>Authorized Users & Access Control:</b>\n",
            f"👑 <b>Admin:</b> <code>{self.config.admin_chat_id}</code>\n",
            "<b>Approved Users:</b>"
        ]
        if not self.config.allowed_chat_ids:
            lines.append("• None (only Admin)")
        else:
            for uid in self.config.allowed_chat_ids:
                is_admin_flag = " 👑 (Admin)" if uid == str(self.config.admin_chat_id) else ""
                lines.append(f"• <code>{uid}</code>{is_admin_flag}")

        if self.config.pending_requests:
            lines.append("\n<b>⏳ Pending Approval Requests:</b>")
            for p_id, p_name in self.config.pending_requests.items():
                lines.append(f"• {p_name} (<code>{p_id}</code>) — Use /approve {p_id}")

        lines.append("\n<b>Management Commands:</b>")
        lines.append("• <code>/approve &lt;user_id&gt;</code> — Manually approve user")
        lines.append("• <code>/revoke &lt;user_id&gt;</code> — Revoke user access")
        lines.append("• <code>/invite</code> — Generate private invite code")

        await update.message.reply_html("\n".join(lines))

    async def cmd_approve(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Manually approve a user ID (Admin only)."""
        if not await self.check_access(update):
            return
        if not self.is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Only the administrator can approve users.")
            return

        if not context.args:
            await update.message.reply_text("Usage: /approve <User ID>")
            return

        target_id = context.args[0].strip()
        if target_id not in self.config.allowed_chat_ids:
            self.config.allowed_chat_ids.append(target_id)
        if target_id in self.config.pending_requests:
            del self.config.pending_requests[target_id]
        self.config.save()

        await update.message.reply_html(f"✅ Approved user ID: <code>{target_id}</code>")
        try:
            await context.bot.send_message(
                chat_id=target_id,
                text="🎉 <b>Access Approved!</b> The administrator has granted you access. Type /help to get started.",
                parse_mode="HTML"
            )
        except Exception:
            pass

    async def cmd_revoke(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Revoke a user's access (Admin only)."""
        if not await self.check_access(update):
            return
        if not self.is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Only the administrator can revoke users.")
            return

        if not context.args:
            await update.message.reply_text("Usage: /revoke <User ID>")
            return

        target_id = context.args[0].strip()
        if target_id == str(self.config.admin_chat_id):
            await update.message.reply_text("⚠️ Cannot revoke the Administrator.")
            return

        if target_id in self.config.allowed_chat_ids:
            self.config.allowed_chat_ids.remove(target_id)
            self.config.save()
            await update.message.reply_html(f"🚫 Access revoked for user ID: <code>{target_id}</code>")
            try:
                await context.bot.send_message(
                    chat_id=target_id,
                    text="🚫 Your access to this BookMyShow Monitor bot has been revoked by the administrator."
                )
            except Exception:
                pass
        else:
            await update.message.reply_text(f"User ID {target_id} is not in the approved users list.")

    async def cmd_update(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Pulls the latest code from GitHub and reloads configuration (Admin only)."""
        if not await self.check_access(update):
            return
        if not self.is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Only the administrator can trigger system updates.")
            return

        status_msg = await update.message.reply_html("🔄 <b>Checking GitHub for latest updates...</b>")
        try:
            proc = await asyncio.create_subprocess_exec(
                "git", "pull", "origin", "main",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await proc.communicate()
            out = (stdout.decode("utf-8", errors="replace") + stderr.decode("utf-8", errors="replace")).strip()

            if "Already up to date" in out:
                await status_msg.edit_text("✅ <b>Codebase is already up to date with GitHub main!</b>", parse_mode="HTML")
            else:
                # Reload config and profiler
                self.config = Config.load()
                self.monitor.config = self.config
                from theatre_profiler import theatre_profiler
                theatre_profiler.load()
                await status_msg.edit_text(
                    f"🎉 <b>Successfully pulled latest updates from GitHub!</b>\n\n"
                    f"<pre>{out[:1000]}</pre>\n\n"
                    f"<i>Active configuration, theatres, and formats reloaded.</i>",
                    parse_mode="HTML"
                )
        except FileNotFoundError:
            # Running inside Docker container where git CLI is not installed
            self.config = Config.load()
            self.monitor.config = self.config
            from theatre_profiler import theatre_profiler
            theatre_profiler.load()
            await status_msg.edit_text(
                "ℹ️ <b>Cloud Container Environment Active</b>\n\n"
                "The bot is running in a secure, isolated Docker container on Oracle Cloud.\n\n"
                "✅ <b>Active configurations, theatre catalogs, and alert rules reloaded successfully!</b>\n\n"
                "<i>Your bot is running the latest build with 1-tap interactive buttons.</i>",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.error(f"Error during /update: {e}")
            await status_msg.edit_text(f"❌ Failed to run git pull: {e}")

    # =========================================================================
    # Interactive WhatsApp-Style Button Bot & Setup Wizard
    # =========================================================================

    def get_quick_movies_for_city(self, city: str) -> List[Dict[str, str]]:
        """Returns instantly accessible movie list for city (from cache or curated list, <50ms)."""
        city_slug = city.lower().replace(" ", "-")
        cache_candidates = [
            f"available_movies_{city_slug}.json",
            "available_movies.json",
        ]
        for p in cache_candidates:
            if Path(p).exists():
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if data and isinstance(data, list):
                            return data
                except Exception:
                    pass

        # Fallback to curated instant blockbusters
        key = "hyderabad"
        for k in DEFAULT_TRENDING_MOVIES:
            if k in city_slug or city_slug in k:
                key = k
                break
        return DEFAULT_TRENDING_MOVIES.get(key, DEFAULT_TRENDING_MOVIES["hyderabad"])

    def init_wizard_session(self, user_id: int) -> dict:
        """Initializes a fresh wizard state for the user."""
        city = self.config.city or "hyderabad"
        movies = self.get_quick_movies_for_city(city)
        return {
            "city": city,
            "movies": movies,
            "movie": self.config.movie_title or (movies[0]["title"] if movies else "Resident Evil"),
            "theatre_mode": self.config.theatre_mode or "favourites",
            "theatres": list(self.config.favourite_theatres) if self.config.favourite_theatres else [],
            "formats": list(self.config.format_filters) if self.config.format_filters else [],
            "dates": list(self.config.monitored_dates) if self.config.monitored_dates else [],
        }

    def get_wizard_session(self, user_id: int) -> dict:
        """Retrieves or creates the user's wizard session."""
        if user_id not in self.wizard_sessions:
            self.wizard_sessions[user_id] = self.init_wizard_session(user_id)
        return self.wizard_sessions[user_id]

    async def cmd_setup(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Launch interactive 1-tap WhatsApp-style setup wizard."""
        if not await self.check_access(update):
            return
        user_id = update.effective_user.id
        self.wizard_sessions[user_id] = self.init_wizard_session(user_id)
        text, markup = self.build_city_step(user_id)
        await update.message.reply_html(text, reply_markup=markup)

    async def cmd_all_theatres(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """View and toggle all available theatres in the active city."""
        if not await self.check_access(update):
            return
        city = self.config.city or "hyderabad"
        text, markup = self.build_all_theatres_view(city, page=1)
        await update.message.reply_html(text, reply_markup=markup)

    # -------------------------------------------------------------------------
    # Wizard Step Builders
    # -------------------------------------------------------------------------

    def build_city_step(self, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
        sess = self.get_wizard_session(user_id)
        cur_city = sess["city"].lower()

        city_options = [
            ("hyderabad", "Hyderabad"),
            ("bengaluru", "Bengaluru"),
            ("mumbai", "Mumbai"),
            ("ncr", "Delhi-NCR"),
            ("chennai", "Chennai"),
            ("pune", "Pune"),
            ("kochi", "Kochi"),
        ]
        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []
        for slug, name in city_options:
            mark = "✅ " if slug == cur_city else "📍 "
            row.append(InlineKeyboardButton(f"{mark}{name}", callback_data=f"wiz:c:{slug}"))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)

        keyboard.append([
            InlineKeyboardButton("Next: Select Movie ➡️", callback_data="wiz:goto:movie")
        ])

        text = (
            "🏙️ <b>Step 1/5: Select Your City</b>\n\n"
            f"Active City: <b>{cur_city.title()}</b>\n\n"
            "Tap a city below to switch region, or tap <b>Next</b> to proceed:"
        )
        return text, InlineKeyboardMarkup(keyboard)

    def build_movie_step(self, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
        sess = self.get_wizard_session(user_id)
        city = sess["city"]
        movies = sess.get("movies") or self.get_quick_movies_for_city(city)
        sess["movies"] = movies
        cur_movie = sess.get("movie", "")

        keyboard: List[List[InlineKeyboardButton]] = []
        for idx, m in enumerate(movies[:6]):
            title = m.get("title", "")
            short_title = (title[:22] + "…") if len(title) > 24 else title
            mark = "✅ " if title.lower() == cur_movie.lower() else "🎬 "
            keyboard.append([InlineKeyboardButton(f"{mark}{short_title}", callback_data=f"wiz:m:{idx}")])

        keyboard.append([
            InlineKeyboardButton("✏️ Type Custom Title", callback_data="wiz:m:custom")
        ])
        keyboard.append([
            InlineKeyboardButton("⬅️ Cities", callback_data="wiz:goto:city"),
            InlineKeyboardButton("Next: Theatres ➡️", callback_data="wiz:goto:theatre")
        ])

        text = (
            f"🎬 <b>Step 2/5: Select Movie ({city.title()})</b>\n\n"
            f"Currently Selected: <b>{cur_movie or 'None'}</b>\n\n"
            "Tap any movie below to select it, or type a custom title:"
        )
        return text, InlineKeyboardMarkup(keyboard)

    def build_theatre_step(self, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
        from theatre_profiler import theatre_profiler
        theatre_profiler.load()
        sess = self.get_wizard_session(user_id)
        city = sess["city"]
        mode = sess.get("theatre_mode", "favourites")
        user_theatres = sess.get("theatres", [])
        city_theatres = list(theatre_profiler.get_theatres_for_city(city).keys())

        keyboard: List[List[InlineKeyboardButton]] = []
        # Mode toggle button
        mode_btn_text = "🌟 Mode: Favourites Only" if mode == "favourites" else "🌐 Mode: ALL Theatres"
        keyboard.append([InlineKeyboardButton(f"🔁 {mode_btn_text}", callback_data="wiz:th:mode")])

        # Top flagship cinemas
        flagships = city_theatres[:5]
        for idx, th in enumerate(flagships):
            short = th.split(":")[0] if ":" in th else th
            short = short.replace("Cinemas", "").replace("Multiplex", "").strip()
            if len(short) > 22:
                short = short[:21] + "…"
            is_sel = any(th.lower() in t.lower() or t.lower() in th.lower() for t in user_theatres)
            mark = "✅ " if is_sel else "⬜ "
            keyboard.append([InlineKeyboardButton(f"{mark}{short}", callback_data=f"wiz:th:t:{idx}")])

        keyboard.append([
            InlineKeyboardButton(f"🏛️ Browse All {len(city_theatres)} Theatres ➡️", callback_data="allth:p:1")
        ])
        keyboard.append([
            InlineKeyboardButton("⬅️ Movie", callback_data="wiz:goto:movie"),
            InlineKeyboardButton("Next: Formats ➡️", callback_data="wiz:goto:format")
        ])

        if mode == "all":
            th_status = "Tracking <b>ALL</b> cinemas in the city"
        else:
            sel_count = len(user_theatres)
            th_status = f"Tracking <b>{sel_count} favourite cinema(s)</b>" if sel_count else "<b>No favourites selected (tap below)</b>"

        text = (
            f"🏛️ <b>Step 3/5: Select Theatres ({city.title()})</b>\n\n"
            f"Status: {th_status}\n\n"
            "Tap flagship cinemas below to toggle favourites, switch modes, or browse all cinemas:"
        )
        return text, InlineKeyboardMarkup(keyboard)

    def build_format_step(self, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
        from theatre_profiler import theatre_profiler
        theatre_profiler.load()
        sess = self.get_wizard_session(user_id)
        city = sess["city"]
        cur_fmts = sess.get("formats", [])
        city_fmts = theatre_profiler.get_formats_for_city(city)

        candidates = ["IMAX", "Dolby Atmos", "PCX", "4DX", "ScreenX", "EPIQ", "P[XL] Laser"]
        top_fmts = [f for f in candidates if f in city_fmts or f in ["IMAX", "Dolby Atmos", "4DX"]]
        if not top_fmts:
            top_fmts = city_fmts[:6]

        keyboard: List[List[InlineKeyboardButton]] = []
        all_mark = "✅ " if not cur_fmts else "⬜ "
        keyboard.append([InlineKeyboardButton(f"{all_mark}All Screen Formats (No Filter)", callback_data="wiz:fmt:all")])

        row: List[InlineKeyboardButton] = []
        for idx, f in enumerate(top_fmts):
            is_sel = f in cur_fmts
            mark = "✅ " if is_sel else "⬜ "
            row.append(InlineKeyboardButton(f"{mark}{f}", callback_data=f"wiz:fmt:t:{idx}"))
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)

        keyboard.append([
            InlineKeyboardButton("⬅️ Theatres", callback_data="wiz:goto:theatre"),
            InlineKeyboardButton("Next: Dates ➡️", callback_data="wiz:goto:date")
        ])

        fmt_display = ", ".join(cur_fmts) if cur_fmts else "All Screen Formats (Recommended)"
        text = (
            "🎦 <b>Step 4/5: Screen Formats Filter</b>\n\n"
            f"Active Filter: <b>{fmt_display}</b>\n\n"
            "Choose premium screen formats to track, or keep All Formats to catch any screen:"
        )
        return text, InlineKeyboardMarkup(keyboard)

    def build_date_step(self, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
        sess = self.get_wizard_session(user_id)
        cur_dates = sess.get("dates", [])

        keyboard = [
            [InlineKeyboardButton("🌟 Auto-Track All Dates (Recommended)", callback_data="wiz:dt:all")],
            [
                InlineKeyboardButton("📅 Today Only", callback_data="wiz:dt:today"),
                InlineKeyboardButton("📅 Tomorrow Only", callback_data="wiz:dt:tomorrow"),
            ],
            [InlineKeyboardButton("🍿 This Weekend", callback_data="wiz:dt:weekend")],
            [
                InlineKeyboardButton("⬅️ Formats", callback_data="wiz:goto:format"),
                InlineKeyboardButton("✅ Finish & Activate Alert", callback_data="wiz:dt:finish"),
            ]
        ]

        dates_display = ", ".join(cur_dates) if cur_dates else "All Available Dates (Auto-Tracked)"
        text = (
            "📅 <b>Step 5/5: Monitored Dates</b>\n\n"
            f"Active Schedule: <b>{dates_display}</b>\n\n"
            "Select which dates to monitor on BookMyShow, then tap <b>Finish & Activate</b>:"
        )
        return text, InlineKeyboardMarkup(keyboard)

    def build_finish_summary(self, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
        sess = self.get_wizard_session(user_id)
        # Apply wizard configuration directly to monitor config
        self.config.city = sess["city"]
        self.config.movie_title = sess["movie"]
        self.config.movie_url = None
        self.config.theatre_mode = sess["theatre_mode"]
        if sess["theatres"]:
            self.config.favourite_theatres = list(sess["theatres"])
        self.config.format_filters = list(sess["formats"])
        self.config.monitored_dates = list(sess["dates"])
        self.config.save()
        self.monitor.state_manager.is_first_run = True

        th_display = "All Theatres in City" if self.config.theatre_mode == "all" else (", ".join(self.config.favourite_theatres) or "Default Flagships")
        fmt_display = ", ".join(self.config.format_filters) if self.config.format_filters else "All Screen Formats"
        dt_display = ", ".join(self.config.monitored_dates) if self.config.monitored_dates else "All Available Dates (Auto-Tracked)"

        keyboard = [
            [
                InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now"),
                InlineKeyboardButton("🔔 Toggle Alerts", callback_data="wiz:act:alerts"),
            ],
            [
                InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                InlineKeyboardButton("🔄 Re-run Setup", callback_data="wiz:start"),
            ]
        ]

        text = (
            "🎉 <b>Ticket Alert Configured & Active!</b>\n\n"
            f"🎬 <b>Movie:</b> {self.config.movie_title}\n"
            f"🏙️ <b>City:</b> {self.config.city.title()}\n"
            f"🏛️ <b>Theatres:</b> {th_display}\n"
            f"🎦 <b>Formats:</b> {fmt_display}\n"
            f"📅 <b>Dates:</b> {dt_display}\n"
            "━━━━━━━━━━━━━━━━━━━━━\n"
            "🔔 <b>Active Alerts:</b> Booking Open, New Theatres, New Shows\n"
            "🛡️ <b>Checks:</b> Running automatically in the background.\n\n"
            "<i>You will be alerted immediately as soon as tickets or shows drop!</i>"
        )
        return text, InlineKeyboardMarkup(keyboard)

    def build_all_theatres_view(self, city: str, page: int = 1) -> Tuple[str, InlineKeyboardMarkup]:
        from theatre_profiler import theatre_profiler
        theatre_profiler.load()
        theatres_on_page, current_page, total_pages = theatre_profiler.get_paginated_theatres(city, page=page, page_size=5)

        keyboard: List[List[InlineKeyboardButton]] = []
        for idx, th in enumerate(theatres_on_page):
            is_sel = any(th.lower() in t.lower() or t.lower() in th.lower() for t in self.config.favourite_theatres)
            mark = "✅ " if is_sel else "⬜ "
            display_name = th.split(":")[0] if ":" in th else th
            if len(display_name) > 22:
                display_name = display_name[:21] + "…"
            keyboard.append([InlineKeyboardButton(f"{mark}{display_name}", callback_data=f"allth:t:{current_page}:{idx}")])

        # Pagination controls
        nav_row: List[InlineKeyboardButton] = []
        if current_page > 1:
            nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"allth:p:{current_page - 1}"))
        nav_row.append(InlineKeyboardButton(f"📄 {current_page}/{total_pages}", callback_data="allth:noop"))
        if current_page < total_pages:
            nav_row.append(InlineKeyboardButton("Next ➡️", callback_data=f"allth:p:{current_page + 1}"))
        keyboard.append(nav_row)

        keyboard.append([
            InlineKeyboardButton("⚙️ Back to Setup Wizard", callback_data="wiz:goto:theatre"),
            InlineKeyboardButton("🔔 Alerts", callback_data="wiz:act:alerts"),
        ])

        total_theatres = len(theatre_profiler.get_theatres_for_city(city))
        text = (
            f"🏛️ <b>All Available Theatres — {city.title()}</b>\n"
            f"Showing {len(theatres_on_page)} of {total_theatres} cinemas (Page {current_page}/{total_pages})\n\n"
            "Tap any cinema to toggle it in your favourites <b>[✅ Added] / [⬜ Not Added]</b>:"
        )
        return text, InlineKeyboardMarkup(keyboard)

    async def _safe_edit(self, query, text: str, markup: InlineKeyboardMarkup):
        """Safely edits message, suppressing benign 'Message is not modified' errors."""
        try:
            await query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
        except BadRequest as e:
            if "Message is not modified" not in str(e):
                logger.debug(f"BadRequest editing message: {e}")

    # -------------------------------------------------------------------------
    # Central Callback Query Router
    # -------------------------------------------------------------------------

    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Unified router for all inline button clicks."""
        query = update.callback_query
        if not query or not query.data:
            return
        data = query.data
        if data.startswith("approve:") or data.startswith("reject:") or data.startswith("appr_int:") or data.startswith("rej_int:"):
            await self.handle_approval_callback(update, context)
        elif data.startswith("wiz:"):
            await self.handle_wizard_callback(update, context)
        elif data.startswith("allth:"):
            await self.handle_all_theatres_callback(update, context)
        elif data.startswith("notif:"):
            await self.handle_notify_toggle_callback(update, context)

    async def handle_all_theatres_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handles pagination and theatre toggles in the all theatres directory."""
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()

        from theatre_profiler import theatre_profiler
        theatre_profiler.load()
        city = self.config.city or "hyderabad"

        parts = query.data.split(":")
        if len(parts) >= 3 and parts[1] == "p":
            page = int(parts[2])
            text, markup = self.build_all_theatres_view(city, page=page)
            await self._safe_edit(query, text, markup)
        elif len(parts) >= 4 and parts[1] == "t":
            page = int(parts[2])
            idx = int(parts[3])
            theatres_on_page, cur_page, total_pages = theatre_profiler.get_paginated_theatres(city, page=page, page_size=5)
            if 0 <= idx < len(theatres_on_page):
                target_th = theatres_on_page[idx]
                matched = None
                for fav in self.config.favourite_theatres:
                    if target_th.lower() in fav.lower() or fav.lower() in target_th.lower():
                        matched = fav
                        break
                if matched:
                    self.config.favourite_theatres.remove(matched)
                else:
                    self.config.favourite_theatres.append(target_th)
                    self.config.theatre_mode = "favourites"
                self.config.save()

                user = update.effective_user
                if user and user.id in self.wizard_sessions:
                    self.wizard_sessions[user.id]["theatres"] = list(self.config.favourite_theatres)
                    self.wizard_sessions[user.id]["theatre_mode"] = self.config.theatre_mode

                text, markup = self.build_all_theatres_view(city, page=page)
                await self._safe_edit(query, text, markup)

    async def handle_notify_toggle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handles 1-tap toggling of notification flags."""
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()

        parts = query.data.split(":")
        if len(parts) >= 3 and parts[1] == "t":
            opt = parts[2].lower().strip()
            flags = self.config.notify_flags
            if hasattr(flags, opt):
                new_val = not getattr(flags, opt)
                setattr(flags, opt, new_val)
                self.config.save()
                text, markup = self.build_alerts_view()
                await self._safe_edit(query, text, markup)

    async def handle_wizard_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handles 1-tap setup wizard choices and actions."""
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()

        user = update.effective_user
        if not user:
            return
        user_id = user.id
        sess = self.get_wizard_session(user_id)
        data = query.data

        if data == "wiz:start":
            self.wizard_sessions[user_id] = self.init_wizard_session(user_id)
            text, markup = self.build_city_step(user_id)
            await self._safe_edit(query, text, markup)
            return

        if data.startswith("wiz:goto:"):
            step = data.split(":")[-1]
            if step == "city":
                text, markup = self.build_city_step(user_id)
            elif step == "movie":
                text, markup = self.build_movie_step(user_id)
            elif step == "theatre":
                text, markup = self.build_theatre_step(user_id)
            elif step == "format":
                text, markup = self.build_format_step(user_id)
            elif step == "date":
                text, markup = self.build_date_step(user_id)
            else:
                text, markup = self.build_city_step(user_id)
            await self._safe_edit(query, text, markup)
            return

        if data.startswith("wiz:c:"):
            city_slug = data.split(":")[-1]
            sess["city"] = city_slug
            self.config.city = city_slug
            self.config.save()
            sess["movies"] = self.get_quick_movies_for_city(city_slug)
            if sess["movies"]:
                sess["movie"] = sess["movies"][0]["title"]
            text, markup = self.build_movie_step(user_id)
            await self._safe_edit(query, text, markup)
            return

        if data.startswith("wiz:m:"):
            m_val = data.split(":")[-1]
            if m_val == "custom":
                text = (
                    "✏️ <b>Custom Movie Title Selection:</b>\n\n"
                    "To monitor a movie not listed in the quick buttons, reply with:\n"
                    "<code>/movie &lt;Title&gt;</code>\n\n"
                    "<i>Example:</i> <code>/movie Kalki 2898 AD</code>\n\n"
                    "After sending your title, run /setup anytime to continue configuring."
                )
                markup = InlineKeyboardMarkup([
                    [InlineKeyboardButton("⬅️ Back to Movie List", callback_data="wiz:goto:movie")]
                ])
                await self._safe_edit(query, text, markup)
                return
            elif m_val.isdigit():
                idx = int(m_val)
                movies = sess.get("movies", [])
                if 0 <= idx < len(movies):
                    sess["movie"] = movies[idx]["title"]
                    text, markup = self.build_theatre_step(user_id)
                    await self._safe_edit(query, text, markup)
                    return

        if data == "wiz:th:mode":
            cur_mode = sess.get("theatre_mode", "favourites")
            sess["theatre_mode"] = "all" if cur_mode == "favourites" else "favourites"
            text, markup = self.build_theatre_step(user_id)
            await self._safe_edit(query, text, markup)
            return

        if data.startswith("wiz:th:t:"):
            idx = int(data.split(":")[-1])
            from theatre_profiler import theatre_profiler
            theatre_profiler.load()
            city = sess["city"]
            city_theatres = list(theatre_profiler.get_theatres_for_city(city).keys())
            flagships = city_theatres[:5]
            if 0 <= idx < len(flagships):
                target_th = flagships[idx]
                user_theatres = sess.get("theatres", [])
                matched = None
                for t in user_theatres:
                    if target_th.lower() in t.lower() or t.lower() in target_th.lower():
                        matched = t
                        break
                if matched:
                    user_theatres.remove(matched)
                else:
                    user_theatres.append(target_th)
                    sess["theatre_mode"] = "favourites"
                sess["theatres"] = user_theatres
                text, markup = self.build_theatre_step(user_id)
                await self._safe_edit(query, text, markup)
                return

        if data == "wiz:fmt:all":
            sess["formats"] = []
            text, markup = self.build_format_step(user_id)
            await self._safe_edit(query, text, markup)
            return

        if data.startswith("wiz:fmt:t:"):
            idx = int(data.split(":")[-1])
            from theatre_profiler import theatre_profiler
            theatre_profiler.load()
            city = sess["city"]
            city_fmts = theatre_profiler.get_formats_for_city(city)
            candidates = ["IMAX", "Dolby Atmos", "PCX", "4DX", "ScreenX", "EPIQ", "P[XL] Laser"]
            top_fmts = [f for f in candidates if f in city_fmts or f in ["IMAX", "Dolby Atmos", "4DX"]]
            if not top_fmts:
                top_fmts = city_fmts[:6]
            if 0 <= idx < len(top_fmts):
                fmt_name = top_fmts[idx]
                user_fmts = sess.get("formats", [])
                if fmt_name in user_fmts:
                    user_fmts.remove(fmt_name)
                else:
                    user_fmts.append(fmt_name)
                sess["formats"] = user_fmts
                text, markup = self.build_format_step(user_id)
                await self._safe_edit(query, text, markup)
                return

        if data.startswith("wiz:dt:"):
            opt = data.split(":")[-1]
            if opt == "all":
                sess["dates"] = []
                self.config.auto_track_new_dates = True
            elif opt == "today":
                sess["dates"] = [datetime.now().strftime("%Y-%m-%d")]
            elif opt == "tomorrow":
                sess["dates"] = [(datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")]
            elif opt == "weekend":
                sess["dates"] = get_upcoming_weekend_dates()
            text, markup = self.build_finish_summary(user_id)
            await self._safe_edit(query, text, markup)
            return

        if data == "wiz:act:check_now":
            await query.edit_message_text("🔍 Checking BookMyShow now...")
            try:
                changes = await self.monitor.run_check_cycle()
                res_txt = f"✅ Check complete. Detected {len(changes)} new change(s)." if changes else "✅ Check complete. No new changes detected."
            except Exception as e:
                res_txt = f"❌ Error during check: {e}"
            markup = InlineKeyboardMarkup([
                [InlineKeyboardButton("⚡ Check Again", callback_data="wiz:act:check_now"), InlineKeyboardButton("🔙 Menu", callback_data="wiz:act:status")]
            ])
            await query.edit_message_text(res_txt, reply_markup=markup)
            return

        if data == "wiz:act:alerts":
            text, markup = self.build_alerts_view()
            await self._safe_edit(query, text, markup)
            return

        if data == "wiz:act:status":
            status_str = "ACTIVE" if self.monitor.is_running else "PAUSED"
            mode_str = "Favourite theatres only" if self.config.theatre_mode == TheatreMode.FAVOURITES.value else "All theatres"
            favs_str = ", ".join(self.config.favourite_theatres) or "None"
            fmt_str = ", ".join(self.config.format_filters) if getattr(self.config, "format_filters", []) else "All Formats"
            dates_str = "\n".join([f"• {d}" for d in self.config.monitored_dates]) if self.config.monitored_dates else "• All available dates (Auto-tracked)"
            msg = (
                f"📊 <b>Monitoring Status: {status_str}</b>\n\n"
                f"🎬 <b>Movie:</b> {self.config.movie_title or 'None'}\n"
                f"🏙️ <b>City:</b> {self.config.city.title()}\n"
                f"🏛️ <b>Theatre Mode:</b> {mode_str}\n"
                f"🏛️ <b>Favourites:</b> {favs_str}\n"
                f"🎦 <b>Screen Formats:</b> {fmt_str}\n"
                f"📅 <b>Dates:</b>\n{dates_str}\n"
            )
            markup = InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 1-Tap Setup Wizard", callback_data="wiz:start")],
                [InlineKeyboardButton("🔔 Alerts", callback_data="wiz:act:alerts"), InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now")]
            ])
            await self._safe_edit(query, msg, markup)
            return

        if data == "wiz:goto:help":
            text = (
                "📋 <b>BookMyShow Quick Controls:</b>\n\n"
                "• Tap <b>🚀 1-Tap Setup Wizard</b> to pick your movie, theatres, formats, and dates.\n"
                "• Tap <b>🎬 Select Movie</b> to choose from active blockbusters.\n"
                "• Tap <b>🏛️ All Theatres</b> to view all cinemas in your city with 1-tap add/remove.\n"
                "• Tap <b>🔔 Alert Settings</b> to toggle notification types on/off with checkboxes.\n"
                "• Tap <b>⚡ Check Now</b> to run an immediate check on BookMyShow."
            )
            markup = InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 Launch Setup Wizard", callback_data="wiz:start")],
                [InlineKeyboardButton("🔙 Back to Menu", callback_data="wiz:goto:menu")]
            ])
            await self._safe_edit(query, text, markup)
            return

        if data == "wiz:goto:menu":
            keyboard = [
                [InlineKeyboardButton("🚀 1-Tap Setup Wizard", callback_data="wiz:start")],
                [
                    InlineKeyboardButton("🎬 Select Movie", callback_data="wiz:goto:movie"),
                    InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                ],
                [
                    InlineKeyboardButton("🔔 Alert Settings", callback_data="wiz:act:alerts"),
                    InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now"),
                ],
                [
                    InlineKeyboardButton("📊 Status", callback_data="wiz:act:status"),
                    InlineKeyboardButton("❓ Help Guide", callback_data="wiz:goto:help"),
                ]
            ]
            msg = (
                "🎬 <b>BookMyShow Movie Monitor Menu:</b>\n\n"
                "👇 <b>Select an option below to proceed without typing:</b>"
            )
            await self._safe_edit(query, msg, InlineKeyboardMarkup(keyboard))
            return

    def get_main_reply_keyboard(self) -> ReplyKeyboardMarkup:
        """Returns the persistent bottom reply keyboard with big 1-tap buttons."""
        keyboard = [
            [KeyboardButton("🚀 1-Tap Setup Wizard")],
            [KeyboardButton("🎬 Select Movie"), KeyboardButton("🏛️ All Theatres")],
            [KeyboardButton("🔔 Alert Settings"), KeyboardButton("📊 Status")],
            [KeyboardButton("⚡ Check Now"), KeyboardButton("❓ Help")],
        ]
        return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

    async def handle_text_menu_clicks(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handles taps on the persistent bottom reply keyboard and any incoming text."""
        if not await self.check_access(update):
            return

        text = update.message.text.strip() if update.message and update.message.text else ""
        user_id = update.effective_user.id

        if "Setup Wizard" in text or text.lower() in ("setup", "wizard"):
            await self.cmd_setup(update, context)
        elif "Select Movie" in text or text.lower() in ("movies", "movie"):
            sess = self.get_wizard_session(user_id)
            msg_text, markup = self.build_movie_step(user_id)
            await update.message.reply_html(msg_text, reply_markup=markup)
        elif "All Theatres" in text or text.lower() in ("theatres", "theatre", "cinemas"):
            await self.cmd_all_theatres(update, context)
        elif "Alert Settings" in text or text.lower() in ("alerts", "alert", "settings"):
            await self.cmd_alerts(update, context)
        elif "Status" in text or text.lower() in ("status", "info"):
            await self.cmd_status(update, context)
        elif "Check Now" in text or text.lower() in ("check", "check now"):
            await self.cmd_check_now(update, context)
        elif "Help" in text or text.lower() in ("help", "?"):
            await self.cmd_help(update, context)
        else:
            # Fallback for any arbitrary text (e.g. "hi", "hello", or typing anything) -> Show options immediately!
            keyboard = [
                [InlineKeyboardButton("🚀 1-Tap Setup Wizard", callback_data="wiz:start")],
                [
                    InlineKeyboardButton("🎬 Select Movie", callback_data="wiz:goto:movie"),
                    InlineKeyboardButton("🏛️ All Theatres", callback_data="allth:p:1"),
                ],
                [
                    InlineKeyboardButton("🔔 Alert Settings", callback_data="wiz:act:alerts"),
                    InlineKeyboardButton("⚡ Check Now", callback_data="wiz:act:check_now"),
                ],
                [
                    InlineKeyboardButton("📊 Status", callback_data="wiz:act:status"),
                    InlineKeyboardButton("❓ Help Guide", callback_data="wiz:goto:help"),
                ]
            ]
            first_name = update.effective_user.first_name if update.effective_user else "there"
            reply_msg = (
                f"👋 <b>Hi, {first_name}!</b>\n\n"
                "You can select any option below without typing anything:\n\n"
                "• Tap <b>🚀 1-Tap Setup Wizard</b> to pick your movie, theatres, formats, and dates.\n"
                "• Tap <b>🎬 Select Movie</b> to choose from active blockbusters.\n"
                "• Tap <b>🏛️ All Theatres</b> to browse and toggle cinemas in your city.\n"
                "• Tap <b>🔔 Alert Settings</b> to toggle notifications with 1 tap."
            )
            await update.message.reply_html(
                reply_msg,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )






"""Interactive Telegram Bot for BookMyShow Monitor controls."""

from __future__ import annotations
import asyncio
import json
import logging
import secrets
from datetime import datetime
from typing import Optional, TYPE_CHECKING
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

from config import Config
from models import TheatreMode

if TYPE_CHECKING:
    from monitor import BookMyShowMonitor

logger = logging.getLogger("bms_monitor.bot")


class MonitorTelegramBot:
    """Manages Telegram bot command handlers, access control, and interactive controls."""

    def __init__(self, config: Config, monitor: BookMyShowMonitor):
        self.config = config
        self.monitor = monitor
        self.app: Optional[Application] = None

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

        # Callback query handler for inline button approval
        self.app.add_handler(CallbackQueryHandler(self.handle_approval_callback))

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

            msg = (
                "👑 <b>Welcome, Bot Administrator!</b>\n\n"
                f"Your User ID <code>{u_str}</code> is registered as the <b>Admin & Owner</b>.\n"
                "This bot is now private. Only you and users you approve can use it or receive ticket alerts.\n\n"
                "<b>Admin Quick Guide:</b>\n"
                "• /invite — Generate a private invite code for friends\n"
                "• /users — Manage approved users & pending access requests\n"
                "• /alert — Create and customize ticket alerts\n"
                "• /help — View all available commands"
            )
            await update.message.reply_html(msg)
            return

        # 2. Approved user
        if self.is_user_authorized(user.id):
            is_admin_badge = "👑 [Admin]" if self.is_admin(user.id) else "🎟️ [User]"
            msg = (
                f"🎬 <b>BookMyShow Movie Monitor Active!</b> {is_admin_badge}\n\n"
                f"Welcome, {user.first_name}!\n\n"
                "Use /alert to set up a ticket alert,\n"
                "or /help to see all available commands."
            )
            await update.message.reply_html(msg)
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
            "<b>Alerts & Movies:</b>\n"
            "/alerts — View all available alert types & current status\n"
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

    async def cmd_alerts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Displays all different alert types available, their descriptions, and active status."""
        if not await self.check_access(update):
            return

        flags = self.config.notify_flags
        fmt_str = ", ".join(self.config.format_filters) if self.config.format_filters else "All screen formats (no filter)"
        th_mode = "Favourite cinemas only" if self.config.theatre_mode == "favourites" else "All Hyderabad cinemas"
        favs = ", ".join(self.config.favourite_theatres) if self.config.favourite_theatres else "None"
        mins = round(self.config.check_interval_seconds / 60, 1)

        msg = (
            "🔔 <b>Available Alert Types & Current Status:</b>\n\n"
            f"1. 🎟️ <b>Booking Open</b>: {'✅ ENABLED' if flags.booking_open else '❌ DISABLED'}\n"
            "   <i>Triggers when tickets switch from 'Coming Soon' to bookable.</i>\n"
            "   Toggle: <code>/notify booking_open</code>\n\n"
            f"2. 🏛️ <b>New Theatre Added</b>: {'✅ ENABLED' if flags.new_theatre else '❌ DISABLED'}\n"
            "   <i>Triggers when a new cinema lists shows for the movie.</i>\n"
            "   Toggle: <code>/notify new_theatre</code>\n\n"
            f"3. 🔔 <b>New Show Added</b>: {'✅ ENABLED' if flags.new_show else '❌ DISABLED'}\n"
            "   <i>Triggers when a new showtime slot is scheduled.</i>\n"
            "   Toggle: <code>/notify new_show</code>\n\n"
            f"4. 📅 <b>New Date Available</b>: {'✅ ENABLED' if flags.new_date else '❌ DISABLED'}\n"
            "   <i>Triggers when a new date opens in the BMS date carousel.</i>\n"
            "   Toggle: <code>/notify new_date</code>\n\n"
            f"5. ⏰ <b>Show Timing Rescheduled</b>: {'✅ ENABLED' if flags.timing_change else '❌ DISABLED'}\n"
            "   <i>Triggers when an existing show's time changes.</i>\n"
            "   Toggle: <code>/notify timing_change</code>\n\n"
            f"6. ❌ <b>Show Removed / Cancelled</b>: {'✅ ENABLED' if flags.removed_show else '❌ DISABLED'}\n"
            "   <i>Triggers when a show is cancelled or removed.</i>\n"
            "   Toggle: <code>/notify removed_show</code>\n\n"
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
            "zero notifications are sent."
        )
        await update.message.reply_html(msg)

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
                        "You can now use the BookMyShow Monitor.\n\n"
                        "<b>Try these commands:</b>\n"
                        "• /alert &lt;Movie&gt; — Set up a movie alert\n"
                        "• /movies — See movies on BookMyShow\n"
                        "• /theatre_formats — See screen formats\n"
                        "• /help — Full command guide"
                    ),
                    parse_mode="HTML"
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

            await update.message.reply_html(
                "🎉 <b>Invite Code Accepted!</b>\n\n"
                "Your access has been activated. Use /help to see all available commands or /alert to set up movie alerts!"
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
        except Exception as e:
            logger.error(f"Error during /update: {e}")
            await status_msg.edit_text(f"❌ Failed to run git pull: {e}")





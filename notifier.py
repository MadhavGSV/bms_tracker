"""Notification formatting and delivery via Telegram."""

from __future__ import annotations
import logging
from typing import Optional
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode

from models import Change, ChangeType

logger = logging.getLogger("bms_monitor.notifier")


class Notifier:
    """Formats and sends Telegram notifications."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        allowed_chat_ids: Optional[List[str]] = None
    ):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.allowed_chat_ids = allowed_chat_ids or []
        self.bot: Optional[Bot] = None
        if self.bot_token:
            self.bot = Bot(token=self.bot_token)

    def format_change_message(self, change: Change) -> str:
        """Formats a change into a clean, markdown-formatted Telegram alert."""
        icon_map = {
            ChangeType.NEW_SHOW: "🔔",
            ChangeType.NEW_THEATRE: "🏛️",
            ChangeType.BOOKING_OPEN: "🎟️",
            ChangeType.REMOVED_SHOW: "❌",
            ChangeType.TIMING_CHANGE: "⏰",
            ChangeType.NEW_DATE: "📅",
        }
        icon = icon_map.get(change.change_type, "📢")
        title_type = change.change_type.value.replace("_", " ").title()

        lines = [
            f"<b>{icon} {change.movie_title} — {title_type}</b>",
            "",
            f"<b>Date:</b> {change.date_str}",
            f"<b>Theatre:</b> {change.theatre_name}",
        ]

        if change.show_time:
            lines.append(f"<b>Time:</b> {change.show_time}")

        lines.extend([
            "",
            f"<i>{change.details}</i>"
        ])

        if change.booking_link:
            lines.extend([
                "",
                f'<a href="{change.booking_link}">👉 Book on BookMyShow</a>'
            ])

        return "\n".join(lines)

    async def send_change(self, change: Change) -> bool:
        """Sends a change notification with a 1-tap booking button."""
        text = self.format_change_message(change)
        reply_markup = None
        if change.booking_link:
            reply_markup = InlineKeyboardMarkup([
                [InlineKeyboardButton("🎟️ Book on BookMyShow", url=change.booking_link)]
            ])
        return await self.send_raw(text, reply_markup=reply_markup)

    async def send_alert(self, title: str, message: str) -> bool:
        """Sends an operational warning or status alert."""
        formatted = f"⚠️ <b>{title}</b>\n\n{message}"
        return await self.send_raw(formatted)

    async def send_raw(self, message_html: str, reply_markup: Optional[InlineKeyboardMarkup] = None) -> bool:
        """Sends HTML message to Telegram (broadcasting to admin and approved users), falling back to console."""
        recipients = set()
        if self.chat_id:
            recipients.add(str(self.chat_id))
        for cid in (self.allowed_chat_ids or []):
            if cid:
                recipients.add(str(cid))

        if self.bot and recipients:
            delivered = False
            for target_id in recipients:
                try:
                    await self.bot.send_message(
                        chat_id=target_id,
                        text=message_html,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=False,
                        reply_markup=reply_markup
                    )
                    delivered = True
                except Exception as e:
                    logger.error(f"Failed to send Telegram message to {target_id}: {e}")
            if delivered:
                logger.info(f"Broadcasted Telegram notification to {len(recipients)} recipient(s).")
                return True

        # Fallback / Console logger
        print("\n" + "="*50)
        print("[NOTIFICATION DELIVERED (CONSOLE/DRY-RUN)]")
        # Strip simple HTML tags for console
        clean_text = (
            message_html.replace("<b>", "")
            .replace("</b>", "")
            .replace("<i>", "")
            .replace("</i>", "")
            .replace('<a href="', "")
            .replace('">', " -> ")
            .replace("</a>", "")
        )
        try:
            print(clean_text)
        except UnicodeEncodeError:
            # Fallback for Windows consoles with restricted codepages (e.g. cp1252)
            safe_text = clean_text.encode("ascii", errors="replace").decode("ascii")
            print(safe_text)
        print("="*50 + "\n")
        return False

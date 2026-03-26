"""Telegram bot notifier tool for email-agent."""

import os
from typing import Optional

import requests


class TelegramBotNotifier:
    """Send notifications to Telegram via Bot API."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        default_chat_id: Optional[str] = None,
    ):
        """Initialize Telegram notifier from args or environment.

        Args:
            bot_token: Telegram bot token. Falls back to TELEGRAM_BOT_TOKEN.
            default_chat_id: Default chat id. Falls back to TELEGRAM_CHAT_ID.
        """
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        self.default_chat_id = (
            default_chat_id or os.getenv("TELEGRAM_CHAT_ID", "")
        ).strip()
        self.api_base = f"https://api.telegram.org/bot{self.bot_token}"

    def telegram_send_text_message(
        self,
        text: str,
        chat_id: str = "",
        parse_mode: Optional[str] = None,
    ) -> str:
        """Send a text message to Telegram.

        Args:
            text: Message text to send.
            chat_id: Target chat id. Uses TELEGRAM_CHAT_ID when omitted.
            parse_mode: Optional "HTML" or "MarkdownV2" (see Telegram sendMessage docs).

        Returns:
            Result status with message id or error details.
        """
        if not self.bot_token:
            return (
                "Failed: TELEGRAM_BOT_TOKEN is missing. "
                "Set TELEGRAM_BOT_TOKEN in .env first."
            )

        target_chat_id = chat_id.strip() if chat_id else self.default_chat_id
        if not target_chat_id:
            return (
                "Failed: chat_id is missing. "
                "Set TELEGRAM_CHAT_ID in .env or pass chat_id explicitly."
            )

        payload: dict = {
            "chat_id": target_chat_id,
            "text": text,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode

        try:
            response = requests.post(
                f"{self.api_base}/sendMessage",
                json=payload,
                timeout=10,
            )
            data = response.json()
        except requests.exceptions.Timeout:
            return "Failed: Telegram API request timed out."
        except requests.exceptions.ConnectionError:
            return "Failed: Cannot connect to Telegram API."
        except Exception as exc:
            return f"Failed: unexpected error while sending Telegram message: {exc}"

        if response.status_code == 200 and data.get("ok"):
            message_id = data.get("result", {}).get("message_id", "unknown")
            return (
                "Telegram message sent successfully. "
                f"chat_id={target_chat_id}, message_id={message_id}"
            )

        description = data.get("description", "unknown Telegram API error")
        return f"Failed: Telegram API error: {description}"

    def telegram_get_bot_identity(self) -> str:
        """Get bot identity from Telegram API.

        Returns:
            Bot identity details or error.
        """
        if not self.bot_token:
            return (
                "Failed: TELEGRAM_BOT_TOKEN is missing. "
                "Set TELEGRAM_BOT_TOKEN in .env first."
            )

        try:
            response = requests.get(f"{self.api_base}/getMe", timeout=10)
            data = response.json()
        except requests.exceptions.Timeout:
            return "Failed: Telegram API request timed out."
        except requests.exceptions.ConnectionError:
            return "Failed: Cannot connect to Telegram API."
        except Exception as exc:
            return f"Failed: unexpected error while fetching bot identity: {exc}"

        if response.status_code == 200 and data.get("ok"):
            result = data.get("result", {})
            username = result.get("username", "")
            first_name = result.get("first_name", "")
            bot_id = result.get("id", "")
            return (
                "Telegram bot identity loaded: "
                f"id={bot_id}, username=@{username}, name={first_name}"
            )

        description = data.get("description", "unknown Telegram API error")
        return f"Failed: Telegram API error: {description}"

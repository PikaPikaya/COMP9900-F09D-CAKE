"""Telegram bot notifier tool for email-agent."""

import os
import re
import time
from typing import Optional

import requests

# Telegram API message length limit
TELEGRAM_MAX_MESSAGE_LENGTH = 4096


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
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ) -> str:
        """Send a text message to Telegram with retry support.

        Args:
            text: Message text to send.
            chat_id: Target chat id. Uses TELEGRAM_CHAT_ID when omitted.
            parse_mode: Optional "HTML" or "MarkdownV2" (see Telegram sendMessage docs).
            max_retries: Maximum retry attempts (default: 3).
            retry_delay: Base delay between retries in seconds (default: 1.0).
                         Actual delay uses exponential backoff: delay * attempt.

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

        # Truncate message if exceeds Telegram limit
        if len(text) > TELEGRAM_MAX_MESSAGE_LENGTH:
            text = text[: TELEGRAM_MAX_MESSAGE_LENGTH - 20] + "\n...(truncated)"

        payload: dict = {
            "chat_id": target_chat_id,
            "text": text,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode

        last_error = ""
        for attempt in range(max_retries):
            try:
                response = requests.post(
                    f"{self.api_base}/sendMessage",
                    json=payload,
                    timeout=10,
                )
                data = response.json()

                if response.status_code == 200 and data.get("ok"):
                    message_id = data.get("result", {}).get("message_id", "unknown")
                    if attempt > 0:
                        return (
                            "Telegram message sent successfully (after retry). "
                            f"chat_id={target_chat_id}, message_id={message_id}"
                        )
                    return (
                        "Telegram message sent successfully. "
                        f"chat_id={target_chat_id}, message_id={message_id}"
                    )

                # API returned error
                description = data.get("description", "unknown Telegram API error")
                last_error = f"Telegram API error: {description}"

                # Handle rate limiting (429 Too Many Requests)
                if "retry after" in description.lower():
                    match = re.search(r"retry after (\d+)", description.lower())
                    if match:
                        wait_time = int(match.group(1))
                        if attempt < max_retries - 1:
                            time.sleep(wait_time)
                            continue

            except requests.exceptions.Timeout:
                last_error = "Telegram API request timed out"
            except requests.exceptions.ConnectionError:
                last_error = "Cannot connect to Telegram API"
            except Exception as exc:
                last_error = f"Unexpected error: {exc}"

            # Wait before retry (exponential backoff), skip on last attempt
            if attempt < max_retries - 1:
                time.sleep(retry_delay * (attempt + 1))

        return f"Failed after {max_retries} attempts: {last_error}"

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

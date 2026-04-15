from __future__ import annotations
from unittest.mock import MagicMock, patch
from tools.telegram_bot import TelegramBotNotifier, TELEGRAM_MAX_MESSAGE_LENGTH


def _bot(token="test-token", chat_id="123456") -> TelegramBotNotifier:
    return TelegramBotNotifier(bot_token=token, default_chat_id=chat_id)
class TestMissingCredentials:
    def test_missing_token_returns_error(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
        monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
        bot = TelegramBotNotifier(bot_token="", default_chat_id="123")
        result = bot.telegram_send_text_message("hi")
        assert "TELEGRAM_BOT_TOKEN" in result
        assert "Failed" in result

    def test_missing_chat_id_returns_error(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
        bot = TelegramBotNotifier(bot_token="tok", default_chat_id="")
        result = bot.telegram_send_text_message("hi")
        assert "chat_id" in result
        assert "Failed" in result

    def test_missing_token_on_get_identity(self, monkeypatch):
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
        bot = TelegramBotNotifier(bot_token="", default_chat_id="")
        result = bot.telegram_get_bot_identity()
        assert "TELEGRAM_BOT_TOKEN" in result


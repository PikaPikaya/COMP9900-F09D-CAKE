"""Tests for tools/telegram_bot.py – TelegramBotNotifier."""

from __future__ import annotations

from unittest.mock import MagicMock, patch


from tools.telegram_bot import TelegramBotNotifier, TELEGRAM_MAX_MESSAGE_LENGTH

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _bot(token="test-token", chat_id="123456") -> TelegramBotNotifier:
    return TelegramBotNotifier(bot_token=token, default_chat_id=chat_id)


# ---------------------------------------------------------------------------
# Missing credentials
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Successful send
# ---------------------------------------------------------------------------


class TestSendSuccess:
    @patch("tools.telegram_bot.requests.post")
    def test_sends_and_returns_message_id(self, mock_post):
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 99}},
        )
        bot = _bot()
        result = bot.telegram_send_text_message("Hello!")
        assert "sent successfully" in result
        assert "99" in result
        assert "123456" in result

    @patch("tools.telegram_bot.requests.post")
    def test_explicit_chat_id_overrides_default(self, mock_post):
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 1}},
        )
        bot = _bot(chat_id="default")
        bot.telegram_send_text_message("msg", chat_id="override")
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["chat_id"] == "override"

    @patch("tools.telegram_bot.requests.post")
    def test_parse_mode_forwarded(self, mock_post):
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 1}},
        )
        bot = _bot()
        bot.telegram_send_text_message("msg", parse_mode="HTML")
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["parse_mode"] == "HTML"


# ---------------------------------------------------------------------------
# Message truncation
# ---------------------------------------------------------------------------


class TestMessageTruncation:
    @patch("tools.telegram_bot.requests.post")
    def test_long_message_is_truncated(self, mock_post):
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 1}},
        )
        bot = _bot()
        long_text = "x" * (TELEGRAM_MAX_MESSAGE_LENGTH + 100)
        bot.telegram_send_text_message(long_text)
        _, kwargs = mock_post.call_args
        sent = kwargs["json"]["text"]
        assert len(sent) <= TELEGRAM_MAX_MESSAGE_LENGTH
        assert "truncated" in sent

    @patch("tools.telegram_bot.requests.post")
    def test_short_message_not_truncated(self, mock_post):
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 1}},
        )
        bot = _bot()
        short = "Hello World"
        bot.telegram_send_text_message(short)
        _, kwargs = mock_post.call_args
        assert kwargs["json"]["text"] == short


# ---------------------------------------------------------------------------
# API errors and retries
# ---------------------------------------------------------------------------


class TestApiErrors:
    @patch("tools.telegram_bot.time.sleep", return_value=None)
    @patch("tools.telegram_bot.requests.post")
    def test_api_error_returns_failure(self, mock_post, mock_sleep):
        mock_post.return_value = MagicMock(
            status_code=400,
            json=lambda: {"ok": False, "description": "Bad Request"},
        )
        bot = _bot()
        result = bot.telegram_send_text_message("msg", max_retries=2)
        assert "Failed" in result

    @patch("tools.telegram_bot.time.sleep", return_value=None)
    @patch("tools.telegram_bot.requests.post")
    def test_connection_error_retries_and_fails(self, mock_post, mock_sleep):
        import requests as req_lib

        mock_post.side_effect = req_lib.exceptions.ConnectionError("no network")
        bot = _bot()
        result = bot.telegram_send_text_message("msg", max_retries=2)
        assert "Failed" in result
        assert mock_post.call_count == 2

    @patch("tools.telegram_bot.time.sleep", return_value=None)
    @patch("tools.telegram_bot.requests.post")
    def test_timeout_error_retries_and_fails(self, mock_post, mock_sleep):
        import requests as req_lib

        mock_post.side_effect = req_lib.exceptions.Timeout("timeout")
        bot = _bot()
        result = bot.telegram_send_text_message("msg", max_retries=2)
        assert "Failed" in result

    @patch("tools.telegram_bot.time.sleep", return_value=None)
    @patch("tools.telegram_bot.requests.post")
    def test_succeeds_on_second_attempt(self, mock_post, mock_sleep):
        import requests as req_lib

        success = MagicMock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 5}},
        )
        mock_post.side_effect = [req_lib.exceptions.ConnectionError(), success]
        bot = _bot()
        result = bot.telegram_send_text_message("msg", max_retries=3)
        assert "sent successfully" in result
        assert "retry" in result.lower()


# ---------------------------------------------------------------------------
# get_bot_identity
# ---------------------------------------------------------------------------


class TestGetBotIdentity:
    @patch("tools.telegram_bot.requests.get")
    def test_success_returns_identity(self, mock_get):
        mock_get.return_value = MagicMock(
            status_code=200,
            json=lambda: {
                "ok": True,
                "result": {"id": 1, "username": "mybot", "first_name": "Test"},
            },
        )
        bot = _bot()
        result = bot.telegram_get_bot_identity()
        assert "mybot" in result
        assert "Test" in result

    @patch("tools.telegram_bot.requests.get")
    def test_api_error_returns_failure(self, mock_get):
        mock_get.return_value = MagicMock(
            status_code=401,
            json=lambda: {"ok": False, "description": "Unauthorized"},
        )
        bot = _bot()
        result = bot.telegram_get_bot_identity()
        assert "Failed" in result
        assert "Unauthorized" in result

    @patch("tools.telegram_bot.requests.get")
    def test_connection_error_returns_failure(self, mock_get):
        import requests as req_lib

        mock_get.side_effect = req_lib.exceptions.ConnectionError()
        bot = _bot()
        result = bot.telegram_get_bot_identity()
        assert "Failed" in result

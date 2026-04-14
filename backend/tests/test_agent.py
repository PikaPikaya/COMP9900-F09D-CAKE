"""Test the Email Agent functionality."""

import os
import shutil
import sys
import importlib
from unittest.mock import patch
from connectonion import Memory
from dotenv import load_dotenv
import pytest

# Load .env for tests
load_dotenv()


class FakeGmail:
    """Test double for Gmail tool that avoids OAuth initialization."""

    def read_inbox(self) -> str:
        return "ok"

    def search_emails(self) -> str:
        return "ok"

    def send(self) -> str:
        return "ok"

    def mark_read(self) -> str:
        return "ok"


class FakeGoogleCalendar:
    """Test double for GoogleCalendar tool."""

    def get_events(self) -> str:
        return "ok"


def _import_agent_module():
    """Import agent module from a clean module cache state."""
    sys.modules.pop("agent", None)
    return importlib.import_module("agent")


def test_agent_creation():
    """Test that agent is created with correct configuration."""
    os.environ["LINKED_GMAIL"] = "true"
    os.environ["OPENONION_API_KEY"] = "test-key"

    with (
        patch("connectonion.Gmail", FakeGmail),
        patch("connectonion.GoogleCalendar", FakeGoogleCalendar),
    ):
        agent_module = _import_agent_module()

    assert agent_module.agent.name == "email-agent"
    assert agent_module.agent.max_iterations == 15


def test_agent_has_email_tools_when_gmail_linked():
    """Test that agent has access to email tools when Gmail is linked."""
    os.environ["LINKED_GMAIL"] = "true"
    os.environ["OPENONION_API_KEY"] = "test-key"

    with (
        patch("connectonion.Gmail", FakeGmail),
        patch("connectonion.GoogleCalendar", FakeGoogleCalendar),
    ):
        agent_module = _import_agent_module()

    tool_names = [tool.name for tool in agent_module.agent.tools]

    assert "read_inbox" in tool_names
    assert "search_emails" in tool_names
    assert "send" in tool_names
    assert "mark_read" in tool_names


def test_agent_no_email_tools_when_not_linked():
    """Test that agent has no email tools when nothing is linked."""
    os.environ.pop("LINKED_GMAIL", None)
    os.environ.pop("LINKED_OUTLOOK", None)
    os.environ["OPENONION_API_KEY"] = "test-key"

    agent_module = _import_agent_module()

    assert not hasattr(agent_module.agent.tools, "gmail")
    assert not hasattr(agent_module.agent.tools, "outlook")


def test_agent_has_memory_tools():
    """Test that agent has access to memory tools."""
    os.environ["LINKED_GMAIL"] = "true"
    os.environ["OPENONION_API_KEY"] = "test-key"

    with (
        patch("connectonion.Gmail", FakeGmail),
        patch("connectonion.GoogleCalendar", FakeGoogleCalendar),
    ):
        agent_module = _import_agent_module()

    tool_names = [tool.name for tool in agent_module.agent.tools]

    assert "write_memory" in tool_names
    assert "read_memory" in tool_names
    assert "list_memories" in tool_names
    assert "search_memory" in tool_names


def test_memory_class_integration():
    """Test that Memory class can be used as tool source."""
    memory = Memory(memory_dir="test_mem")

    assert hasattr(memory, "write_memory")
    assert hasattr(memory, "read_memory")
    assert hasattr(memory, "list_memories")
    assert hasattr(memory, "search_memory")

    if os.path.exists("test_mem"):
        shutil.rmtree("test_mem")


@pytest.mark.real_api
def test_agent_basic_query():
    """Test agent can process a basic query (requires API key).

    Run with: pytest tests/ -m real_api
    """
    if os.getenv("RUN_REAL_API_TESTS", "").lower() != "true":
        pytest.skip("Set RUN_REAL_API_TESTS=true to run real_api tests")

    if not os.getenv("OPENONION_API_KEY"):
        pytest.skip("OPENONION_API_KEY not set for real_api test")

    os.environ["LINKED_GMAIL"] = "true"

    with (
        patch("connectonion.Gmail", FakeGmail),
        patch("connectonion.GoogleCalendar", FakeGoogleCalendar),
    ):
        agent_module = _import_agent_module()

    result = agent_module.agent.input("List my memories")
    assert result is not None
    assert isinstance(result, str)

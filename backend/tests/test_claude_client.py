from types import SimpleNamespace

import pytest

from app import claude_client


class FakeClient:
    """Stands in for Anthropic so tests need no key and no network."""

    def __init__(self):
        self.messages = self
        self.request = None

    def create(self, **kwargs):
        self.request = kwargs
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="hola")])


def test_ask_claude_returns_reply_text():
    fake = FakeClient()

    assert claude_client.ask_claude("ping", client=fake) == "hola"
    assert fake.request["messages"] == [{"role": "user", "content": "ping"}]


def test_missing_key_raises_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(claude_client, "ENV_FILE", tmp_path / ".env")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        claude_client.get_client()

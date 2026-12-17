"""Single entry point to Claude. The API key stays in the backend."""

import os
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

# The .env file lives in the repository root and is ignored by git.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
MODEL = "claude-sonnet-5-5"


def get_client() -> Anthropic:
    """Build a client, failing early with a clear message if the key is missing."""
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is missing: add it to the .env file")
    return Anthropic(api_key=api_key, timeout=30.0)


def ask_claude(prompt: str, client: Anthropic | None = None) -> str:
    """Send one message and return the text of the reply."""
    client = client or get_client()
    message = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in message.content if block.type == "text")


def parse_with_claude(system: str, prompt: str, output_format: type, client: Anthropic | None = None):
    """Send one message and return the reply already validated against a Pydantic model."""
    client = client or get_client()
    return client.messages.parse(
        model=MODEL,
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=output_format,
    )

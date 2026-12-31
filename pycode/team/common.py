"""Shared helpers for building agents."""
from __future__ import annotations

from pathlib import Path

PROMPT_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    """Read an agent's instructions from pycode/team/prompts/<name>.md."""
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
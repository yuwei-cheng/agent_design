"""Skill-loading helper.

Skills are markdown files. Prompts compose themselves by loading skill
text at import time.

Usage:
    from agent.skills import load
    text = load("system_prompt")      # skills/system_prompt.md
    text = load("search_protocol")    # skills/search_protocol.md
"""

from pathlib import Path

_SKILLS_DIR = Path(__file__).parent


def load(name: str) -> str:
    """Read a skill markdown file. `name` is a path relative to skills/, no extension."""
    path = _SKILLS_DIR / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"skill not found: {path}")
    return path.read_text(encoding="utf-8").rstrip()

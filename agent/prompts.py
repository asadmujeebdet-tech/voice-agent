"""Editable prompt files with hardcoded safety guardrails.

Tone, examples and business wording live in ``prompts/*.md`` so they
can be changed without touching code. Safety rules do NOT live only
in prompts: validation, allowlists and evidence checks in Python
enforce them even if a prompt file is edited badly. The loader fails
closed if a required placeholder is missing, so a broken edit is
caught by tests/startup instead of silently degrading the agent.
"""

from pathlib import Path
from string import Template

from .core import ROOT, Problem

PROMPTS_DIR = ROOT / "prompts"

REQUIRED = {
    "planner": {"today", "allowed_tools", "selected_source", "previous_context", "catalog"},
    "converse": {"persona", "language"},
    "persona": set(),
    "clarify": set(),
}

_cache = {}


def load_prompt(name, **values):
    if name not in REQUIRED:
        raise Problem(f"Unknown prompt: {name}")
    if name not in _cache:
        path = PROMPTS_DIR / f"{name}.md"
        try:
            _cache[name] = path.read_text(encoding="utf-8")
        except OSError:
            raise Problem(
                f"Prompt file missing: prompts/{name}.md. Restore it and restart."
            ) from None
    text = _cache[name]
    missing = [key for key in REQUIRED[name] if f"${key}" not in text]
    if missing:
        raise Problem(
            f"prompts/{name}.md is missing required placeholder(s): "
            + ", ".join("$" + m for m in sorted(missing))
        )
    return Template(text).safe_substitute(values)


def persona():
    return load_prompt("persona").strip()

"""Persist only discovered resource metadata; never OAuth credentials or tokens."""

import json, os
from pathlib import Path
from .core import HOME, Resource


class InventoryStore:
    def __init__(self, path=None):
        HOME.mkdir(parents=True, exist_ok=True)
        self.path = Path(path) if path else HOME / "accounts.json"

    def load(self, owners):
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            allowed = set(owners)
            return [
                Resource.model_validate(x) for x in raw if x.get("owner") in allowed
            ]
        except (OSError, ValueError, TypeError):
            return []

    def save(self, resources):
        data = [r.model_dump() for r in resources]
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

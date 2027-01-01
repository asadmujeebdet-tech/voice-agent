"""Persist user-defined multilingual account aliases and account groups.

Only opaque resource keys and display aliases are stored; OAuth material is never
accepted by this module or written to the catalog.
"""

import json
import os
import re
from pathlib import Path

from .core import HOME, Problem


class AccountCatalog:
    LANGUAGES = {"en", "ur", "ur-Latn", "pa", "pa-Shahmukhi", "hi", "ar"}
    MAX_GROUPS = 40
    MAX_MEMBERS = 100

    def __init__(self, path=None):
        HOME.mkdir(parents=True, exist_ok=True)
        self.path = Path(path) if path else HOME / "catalog.json"

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            aliases = data.get("aliases", {})
            groups = data.get("groups", {})
            if not isinstance(aliases, dict) or not isinstance(groups, dict):
                raise ValueError
            return {"aliases": aliases, "groups": groups}
        except (OSError, ValueError, TypeError):
            return {"aliases": {}, "groups": {}}

    def public(self):
        data = self.load()
        return {
            "aliases": data["aliases"],
            "groups": data["groups"],
        }

    def save(self, aliases, groups, resources):
        allowed = {r.key for r in resources}
        clean_aliases = {}
        for key, values in aliases.items():
            if key not in allowed or not isinstance(values, dict):
                raise Problem(
                    "An alias references an unavailable account. Refresh accounts and retry."
                )
            clean = {}
            for lang, value in values.items():
                if lang not in self.LANGUAGES or not isinstance(value, str):
                    continue
                value = value.strip()
                if value:
                    if len(value) > 80:
                        raise Problem("Account aliases must be 80 characters or fewer.")
                    clean[lang] = value
            if clean:
                clean_aliases[key] = clean

        if len(groups) > self.MAX_GROUPS:
            raise Problem("You can create up to 40 account groups.")
        clean_groups = {}
        for name, members in groups.items():
            if not isinstance(name, str) or not re.fullmatch(
                r"[\w .()\-]{1,60}", name.strip()
            ):
                raise Problem(
                    "Group names may contain letters, numbers, spaces, dots, parentheses and hyphens."
                )
            if not isinstance(members, list) or len(members) > self.MAX_MEMBERS:
                raise Problem("An account group has too many members.")
            chosen = list(dict.fromkeys(x for x in members if isinstance(x, str)))
            if any(x not in allowed for x in chosen):
                raise Problem(
                    "A group references an unavailable account. Refresh accounts and retry."
                )
            clean_groups[name.strip()] = chosen

        data = {"aliases": clean_aliases, "groups": clean_groups}
        self.path.parent.mkdir(parents=True, exist_ok=True)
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
        return self.public()

    def prune(self, resources):
        """Drop stale account keys after discovery or identity removal."""
        data = self.load()
        allowed = {r.key for r in resources}
        aliases = {
            key: value for key, value in data["aliases"].items() if key in allowed
        }
        groups = {
            name: [key for key in members if key in allowed]
            for name, members in data["groups"].items()
        }
        return self.save(aliases, groups, resources)

    def resources_for_group(self, scope, resources):
        if not scope.startswith("group:"):
            return []
        name = scope[6:]
        members = self.load()["groups"].get(name, [])
        selected = set(members)
        return [r for r in resources if r.key in selected]

    def match_alias(self, question, language, resources):
        aliases = self.load()["aliases"]
        q = question.casefold()
        matches = []
        language_variants = {
            "ur": {"ur", "ur-Latn", "pa-Shahmukhi"},
            "pa": {"pa", "pa-Shahmukhi"},
        }.get(language, {language})
        for resource in resources:
            for lang, alias in aliases.get(resource.key, {}).items():
                if lang in language_variants and re.search(
                    r"(?<!\w)" + re.escape(alias.casefold()) + r"(?!\w)", q
                ):
                    matches.append(resource)
                    break
        # An alias is useful only when it identifies one account uniquely.
        return matches[0] if len(matches) == 1 else None

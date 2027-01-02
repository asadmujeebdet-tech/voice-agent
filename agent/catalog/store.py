import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from ..core import HOME


class CatalogStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else HOME / "field_catalog.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self.lock, sqlite3.connect(self.path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS fields ("
                "source TEXT NOT NULL, resource TEXT NOT NULL, api_name TEXT NOT NULL,"
                "display_name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',"
                "kind TEXT NOT NULL, type TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT '',"
                "additive INTEGER NOT NULL DEFAULT 0, filterable INTEGER NOT NULL DEFAULT 0,"
                "sortable INTEGER NOT NULL DEFAULT 0, compatible_with TEXT NOT NULL DEFAULT '[]',"
                "synonyms TEXT NOT NULL DEFAULT '[]', refreshed_at TEXT NOT NULL,"
                "PRIMARY KEY (source, resource, api_name))"
            )

    @staticmethod
    def _deduplicate(fields):
        """Merge repeated API field definitions before writing the unique-key table."""
        unique = {}
        for raw in fields:
            item = dict(raw)
            name = item.get("api_name")
            kind = item.get("kind")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Catalog fields require a non-empty api_name")
            if not isinstance(kind, str) or not kind:
                raise ValueError(f"Catalog field {name!r} requires a kind")

            existing = unique.get(name)
            if existing is None:
                item["compatible_with"] = list(item.get("compatible_with") or [])
                item["synonyms"] = list(item.get("synonyms") or [])
                unique[name] = item
                continue

            if existing["kind"] != kind:
                raise ValueError(
                    f"Conflicting catalog kinds for API field {name!r}: "
                    f"{existing['kind']!r} and {kind!r}"
                )

            for key in ("compatible_with", "synonyms"):
                existing[key] = list(dict.fromkeys(
                    [*existing.get(key, []), *(item.get(key) or [])]
                ))
            for key in ("additive", "filterable", "sortable"):
                existing[key] = bool(existing.get(key) or item.get(key))
            for key in ("display_name", "description", "type", "unit"):
                if not existing.get(key) and item.get(key):
                    existing[key] = item[key]

        return list(unique.values())

    def replace(self, source, resource, fields):
        # Validate and merge before deleting anything, so bad discovery data cannot
        # wipe out the last known-good catalog for this resource.
        normalized = self._deduplicate(fields)
        stamp = datetime.now(timezone.utc).isoformat()
        with self.lock, sqlite3.connect(self.path) as conn:
            conn.execute("DELETE FROM fields WHERE source=? AND resource=?", (source, resource))
            for item in normalized:
                conn.execute(
                    "INSERT INTO fields(source,resource,api_name,display_name,description,kind,type,"
                    "unit,additive,filterable,sortable,compatible_with,synonyms,refreshed_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        source, resource, item["api_name"],
                        item.get("display_name", item["api_name"]),
                        item.get("description", ""), item["kind"], item.get("type", ""),
                        item.get("unit", ""), int(item.get("additive", False)),
                        int(item.get("filterable", False)), int(item.get("sortable", False)),
                        json.dumps(item.get("compatible_with", [])),
                        json.dumps(item.get("synonyms", [])), stamp,
                    ),
                )

    def fields(self, source, resource=""):
        with self.lock, sqlite3.connect(self.path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM fields WHERE source=? AND (?='' OR resource=?)",
                (source, resource, resource),
            ).fetchall()
        return [
            {
                **dict(row),
                "additive": bool(row["additive"]),
                "filterable": bool(row["filterable"]),
                "sortable": bool(row["sortable"]),
                "compatible_with": json.loads(row["compatible_with"]),
                "synonyms": json.loads(row["synonyms"]),
            }
            for row in rows
        ]

    def search(self, source, resource, text, limit=15):
        needle = text.casefold()
        matches = []
        for field in self.fields(source, resource):
            hay = " ".join(
                [field["api_name"], field["display_name"], field["description"], *field["synonyms"]]
            ).casefold()
            score = sum(1 for word in needle.split() if word in hay)
            if score:
                matches.append((score, field))
        matches.sort(key=lambda item: (-item[0], item[1]["api_name"]))
        return [field for _, field in matches[:limit]]

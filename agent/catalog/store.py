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

    def replace(self, source, resource, fields):
        stamp = datetime.now(timezone.utc).isoformat()
        with self.lock, sqlite3.connect(self.path) as conn:
            conn.execute("DELETE FROM fields WHERE source=? AND resource=?", (source, resource))
            for item in fields:
                conn.execute(
                    "INSERT INTO fields(source,resource,api_name,display_name,description,kind,type,"
                    "unit,additive,filterable,sortable,compatible_with,synonyms,refreshed_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        source, resource, item["api_name"], item.get("display_name", item["api_name"]),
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

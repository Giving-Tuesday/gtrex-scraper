"""
scholar_cache.py
Light-weight on-disk cache for parsed Google Scholar results.
Stores *only* the structured `ResultCollection` so we never
re-parse the same query within a TTL window.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from hashlib import sha1
from pathlib import Path

import msgspec

from .scholar_models import ResultCollection, ScholarQuery, ScholarResult

_DEFAULT_PATH = Path.home() / ".cache" / "gsfetcher" / "results.db"
_TTL_DAYS = 30


class QueryCache:
    """SQLite-backed cache keyed by a stable SHA-1 of the query."""
    
    def __init__(self, db_path: Path | str = _DEFAULT_PATH, ttl_days: int = _TTL_DAYS):
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl = timedelta(days=ttl_days)

        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS cache (
                   key        TEXT PRIMARY KEY,
                   created_at INTEGER,      -- unix epoch seconds
                   payload    BLOB          -- msgspec-encoded ResultCollection
               )"""
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_created ON cache(created_at)")  # fast expiry
        self.conn.commit()

        
    def get(self, query: ScholarQuery) -> ResultCollection | None:
        k = _hash_query(query)
        row = self.conn.execute(
            "SELECT created_at, payload FROM cache WHERE key=?", (k,)
        ).fetchone()
        if not row:
            return None

        ts, blob = row
        if datetime.now(UTC) - datetime.fromtimestamp(ts, UTC) > self.ttl:
            self.delete(k)
            return None

        payload = msgspec.json.decode(blob)          # <- dict

        # -- RE-HYDRATE ----------------------------------------------------
        query_obj   = ScholarQuery(**payload["query"])
        result_objs = [ScholarResult(**r) for r in payload["results"]]

        return ResultCollection(
            results=result_objs,
            query=query_obj,
            total_results=payload.get("total_results"),
            timestamp=payload.get("timestamp"),
        )


    def set(self, query: ScholarQuery, results: ResultCollection) -> None:
        blob = msgspec.json.encode(results.model_dump(mode="json"))
        self.conn.execute(
            "REPLACE INTO cache (key, created_at, payload) VALUES (?, ?, ?)",
            (_hash_query(query), int(datetime.now(UTC).timestamp()), blob),
        )
        self.conn.commit()

    # ---------- Helpers ---------- #

    def delete(self, key: str) -> None:
        self.conn.execute("DELETE FROM cache WHERE key=?", (key,))
        self.conn.commit()

    def purge_expired(self) -> None:
        cutoff = int((datetime.now(UTC) - self.ttl).timestamp())
        self.conn.execute("DELETE FROM cache WHERE created_at < ?", (cutoff,))
        self.conn.commit()


def _hash_query(q: ScholarQuery) -> str:
    """
    A *stable* identifier: lower-cased query text + sorted params + max_results.
    """
    key_material = "|".join(
        [
            q.query.lower().strip(),
            q.type,
            str(q.max_results),
            "&".join(f"{k}={v}" for k, v in sorted(q.params.items())),
        ]
    )
    return sha1(key_material.encode()).hexdigest()

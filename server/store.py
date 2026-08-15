"""SQLite 存储：下载记录 + 订阅。"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    info_hash TEXT NOT NULL UNIQUE,
    bangumi_id TEXT,
    bangumi_title TEXT,
    subtitle_group_id TEXT,
    subtitle_group_name TEXT,
    title TEXT,
    magnet TEXT,
    size TEXT,
    status TEXT DEFAULT 'added',
    added_at TEXT DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bangumi_id TEXT NOT NULL,
    bangumi_title TEXT,
    subtitle_group_id TEXT NOT NULL,
    subtitle_group_name TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    last_checked_at TEXT,
    UNIQUE(bangumi_id, subtitle_group_id)
);
"""


class Store:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def _execute(self, sql: str, params: tuple = ()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._conn.execute(sql, params)
            return cur.fetchall()

    # ---- downloads ----
    def has_info_hash(self, info_hash: str) -> bool:
        row = self._query(
            "SELECT 1 FROM downloads WHERE info_hash = ? LIMIT 1",
            (info_hash.lower(),),
        )
        return bool(row)

    def add_download(self, *, info_hash: str, bangumi_id: str | None = None,
                     bangumi_title: str | None = None,
                     subtitle_group_id: str | None = None,
                     subtitle_group_name: str | None = None,
                     title: str | None = None, magnet: str | None = None,
                     size: str | None = None, status: str = "added") -> int:
        with self._lock:
            cur = self._conn.execute(
                """INSERT OR IGNORE INTO downloads
                   (info_hash, bangumi_id, bangumi_title, subtitle_group_id,
                    subtitle_group_name, title, magnet, size, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (info_hash.lower(), bangumi_id, bangumi_title, subtitle_group_id,
                 subtitle_group_name, title, magnet, size, status),
            )
            self._conn.commit()
            return cur.lastrowid

    def list_downloads(self, limit: int = 50) -> list[sqlite3.Row]:
        return self._query(
            "SELECT * FROM downloads ORDER BY id DESC LIMIT ?", (limit,)
        )

    def count_downloads(self) -> int:
        row = self._query("SELECT COUNT(*) AS c FROM downloads")
        return row[0]["c"] if row else 0

    # ---- subscriptions ----
    def add_subscription(self, *, bangumi_id: str, bangumi_title: str | None,
                         subtitle_group_id: str, subtitle_group_name: str | None) -> int:
        with self._lock:
            cur = self._conn.execute(
                """INSERT OR IGNORE INTO subscriptions
                   (bangumi_id, bangumi_title, subtitle_group_id, subtitle_group_name)
                   VALUES (?, ?, ?, ?)""",
                (bangumi_id, bangumi_title, subtitle_group_id, subtitle_group_name),
            )
            self._conn.commit()
            if cur.lastrowid:
                return cur.lastrowid
            row = self._conn.execute(
                "SELECT id FROM subscriptions WHERE bangumi_id=? AND subtitle_group_id=?",
                (bangumi_id, subtitle_group_id),
            ).fetchone()
            return row["id"] if row else 0

    def remove_subscription(self, subscription_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM subscriptions WHERE id=?", (subscription_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def list_subscriptions(self) -> list[sqlite3.Row]:
        return self._query("SELECT * FROM subscriptions ORDER BY id DESC")

    def get_subscription(self, subscription_id: int) -> sqlite3.Row | None:
        rows = self._query("SELECT * FROM subscriptions WHERE id=?", (subscription_id,))
        return rows[0] if rows else None

    def touch_subscription(self, subscription_id: int):
        self._execute(
            "UPDATE subscriptions SET last_checked_at=datetime('now','localtime') WHERE id=?",
            (subscription_id,),
        )

    def close(self):
        with self._lock:
            self._conn.close()

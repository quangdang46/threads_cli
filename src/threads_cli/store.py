"""SQLite storage for `threads db build` / `threads db query`."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    username TEXT,
    name TEXT,
    biography TEXT,
    profile_pic_url TEXT,
    is_verified INTEGER,
    follower_count INTEGER,
    following_count INTEGER,
    bio_links TEXT,
    is_private INTEGER,
    is_threads_only_user INTEGER,
    url TEXT,
    fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS posts (
    id TEXT PRIMARY KEY,
    shortcode TEXT,
    text TEXT,
    media_type TEXT,
    media_urls TEXT,
    links TEXT,
    permalink TEXT,
    username TEXT,
    user_id TEXT,
    timestamp TEXT,
    like_count INTEGER,
    reply_count INTEGER,
    repost_count INTEGER,
    quote_count INTEGER,
    reshare_count INTEGER,
    is_quote_post INTEGER,
    is_reply INTEGER,
    quoted_post_id TEXT,
    reply_to_id TEXT,
    reply_to_author_id TEXT,
    reply_to_username TEXT,
    reply_level INTEGER,
    root_post_author_id TEXT,
    root_post_author_username TEXT,
    user_verified INTEGER,
    has_media INTEGER,
    fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS replies (
    id TEXT PRIMARY KEY,
    parent_id TEXT,
    root_id TEXT,
    shortcode TEXT,
    text TEXT,
    links TEXT,
    username TEXT,
    user_id TEXT,
    user_verified INTEGER,
    permalink TEXT,
    timestamp TEXT,
    like_count INTEGER,
    reply_count INTEGER,
    media_type TEXT,
    media_urls TEXT,
    is_reply INTEGER,
    reply_level INTEGER,
    reply_to_author_id TEXT,
    reply_to_author_username TEXT,
    root_post_author_id TEXT,
    root_post_author_username TEXT,
    fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS reposts (
    repost_id TEXT PRIMARY KEY,
    repost_shortcode TEXT,
    reposter_id TEXT,
    reposted_by TEXT,
    reposted_at TEXT,
    id TEXT,
    shortcode TEXT,
    text TEXT,
    media_type TEXT,
    media_urls TEXT,
    links TEXT,
    permalink TEXT,
    username TEXT,
    user_id TEXT,
    user_verified INTEGER,
    timestamp TEXT,
    like_count INTEGER,
    reply_count INTEGER,
    repost_count INTEGER,
    quote_count INTEGER,
    reshare_count INTEGER,
    is_quote_post INTEGER,
    is_reply INTEGER,
    quoted_post_id TEXT,
    reply_to_id TEXT,
    reply_to_author_id TEXT,
    reply_to_username TEXT,
    reply_level INTEGER,
    root_post_author_id TEXT,
    root_post_author_username TEXT,
    has_media INTEGER,
    fetched_at TEXT
);
"""

PROFILE_COLS = [
    "id", "username", "name", "biography", "profile_pic_url", "is_verified",
    "follower_count", "following_count", "bio_links", "is_private",
    "is_threads_only_user", "url", "fetched_at",
]
POST_COLS = [
    "id", "shortcode", "text", "media_type", "media_urls", "links", "permalink",
    "username", "user_id", "user_verified", "timestamp", "like_count", "reply_count",
    "repost_count", "quote_count", "reshare_count", "is_quote_post", "is_reply",
    "quoted_post_id", "reply_to_id", "reply_to_author_id", "reply_to_username",
    "reply_level", "root_post_author_id", "root_post_author_username",
    "has_media", "fetched_at",
]
REPLY_COLS = [
    "id", "parent_id", "root_id", "shortcode", "text", "links", "username", "user_id",
    "user_verified", "permalink", "timestamp", "like_count", "reply_count",
    "media_type", "media_urls", "is_reply", "reply_level", "reply_to_author_id",
    "reply_to_author_username", "root_post_author_id", "root_post_author_username",
    "fetched_at",
]
REPOST_COLS = [
    "repost_id", "repost_shortcode", "reposter_id", "reposted_by", "reposted_at",
] + POST_COLS


def _cell(v: Any) -> Any:
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return int(v)
    return v


INTEGER_COLS = {
    "is_verified", "follower_count", "following_count", "is_private",
    "is_threads_only_user", "like_count", "reply_count", "repost_count",
    "quote_count", "reshare_count", "is_quote_post", "is_reply", "user_verified",
    "has_media", "reply_level",
}


def _ensure_columns(conn: sqlite3.Connection) -> None:
    expected = {
        "profiles": PROFILE_COLS,
        "posts": POST_COLS,
        "replies": REPLY_COLS,
        "reposts": REPOST_COLS,
    }
    for table, cols in expected.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for col in cols:
            if col in existing:
                continue
            col_type = "INTEGER" if col in INTEGER_COLS else "TEXT"
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(SCHEMA)
    _ensure_columns(conn)
    conn.commit()
    return conn


def upsert(conn: sqlite3.Connection, table: str, cols: list[str], row: dict) -> None:
    keys = [c for c in cols if c in row]
    values = [_cell(row[c]) for c in keys]
    placeholders = ",".join("?" for _ in keys)
    conn.execute(
        f"INSERT OR REPLACE INTO {table} ({','.join(keys)}) VALUES ({placeholders})",
        values,
    )


def insert_many(conn: sqlite3.Connection, table: str, cols: list[str], rows: Iterable[dict]) -> int:
    n = 0
    for r in rows:
        upsert(conn, table, cols, r)
        n += 1
    conn.commit()
    return n


def query(db_path: str | Path, sql: str) -> tuple[list[str], list[tuple]]:
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        return cols, cur.fetchall()
    finally:
        conn.close()


class Store:
    """Thin wrapper around a SQLite file with upsert helpers."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.conn = connect(self.path)

    def put_profile(self, profile) -> None:
        upsert(self.conn, "profiles", PROFILE_COLS, profile.to_dict())
        self.conn.commit()

    def put_post(self, post) -> None:
        upsert(self.conn, "posts", POST_COLS, post.to_dict())
        self.conn.commit()

    def put_reply(self, reply) -> None:
        upsert(self.conn, "replies", REPLY_COLS, reply.to_dict())
        self.conn.commit()

    def put_repost(self, repost) -> None:
        upsert(self.conn, "reposts", REPOST_COLS, repost.to_dict())
        self.conn.commit()

    def query(self, sql: str) -> tuple[list[str], list[tuple]]:
        return query(self.path, sql)

    def close(self) -> None:
        self.conn.close()

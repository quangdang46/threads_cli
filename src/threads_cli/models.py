from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field
from typing import Any

WEB_BASE = "https://www.threads.com"


def _clean(value: Any) -> Any:
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return value


@dataclass
class Identity:
    kind: str = "unknown"
    handle: str = ""
    shortcode: str = ""
    pk: str = ""
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class Profile:
    id: str = ""
    username: str = ""
    name: str = ""
    biography: str = ""
    profile_pic_url: str = ""
    is_verified: bool = False
    follower_count: int = 0
    following_count: int = 0
    is_private: bool = False
    is_threads_only_user: bool | None = None
    bio_links: list[dict[str, Any]] = field(default_factory=list)
    url: str = ""
    fetched_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class Media:
    kind: str
    url: str
    width: int | None = None
    height: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class Post:
    id: str = ""
    shortcode: str = ""
    text: str = ""
    links: list[dict[str, Any]] = field(default_factory=list)
    media_type: str = ""
    media_urls: list[str] = field(default_factory=list)
    media: list[Media] = field(default_factory=list)
    permalink: str = ""
    username: str = ""
    user_id: str = ""
    user_verified: bool | None = None
    timestamp: dt.datetime | None = None
    like_count: int = 0
    reply_count: int = 0
    repost_count: int = 0
    quote_count: int = 0
    reshare_count: int = 0
    is_quote_post: bool = False
    quoted_post_id: str = ""
    is_reply: bool = False
    reply_to_id: str = ""
    reply_to_username: str = ""
    has_media: bool = False
    fetched_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def to_dict(self) -> dict[str, Any]:
        data = _clean(asdict(self))
        return data


@dataclass
class Reply:
    id: str = ""
    parent_id: str = ""
    root_id: str = ""
    shortcode: str = ""
    text: str = ""
    links: list[dict[str, Any]] = field(default_factory=list)
    username: str = ""
    user_id: str = ""
    user_verified: bool | None = None
    permalink: str = ""
    timestamp: dt.datetime | None = None
    like_count: int = 0
    reply_count: int = 0
    media_type: str = ""
    media_urls: list[str] = field(default_factory=list)
    is_reply: bool = True
    fetched_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class SearchResult:
    id: str = ""
    query: str = ""
    text: str = ""
    username: str = ""
    permalink: str = ""
    timestamp: dt.datetime | None = None
    media_type: str = ""
    is_reply: bool = False
    is_quote_post: bool = False
    search_type: str = ""
    searched_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class OEmbedResult:
    url: str
    type: str = ""
    version: str = ""
    html: str = ""
    provider_name: str = ""
    provider_url: str = ""
    width: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


def reply_from_post(post: Post, parent_id: str = "", root_id: str = "") -> Reply:
    return Reply(
        id=post.id,
        parent_id=parent_id or root_id or post.reply_to_id,
        root_id=root_id or post.id,
        shortcode=post.shortcode,
        text=post.text,
        links=post.links,
        username=post.username,
        user_id=post.user_id,
        user_verified=post.user_verified,
        permalink=post.permalink,
        timestamp=post.timestamp,
        like_count=post.like_count,
        reply_count=post.reply_count,
        media_type=post.media_type,
        media_urls=post.media_urls,
        is_reply=True,
    )

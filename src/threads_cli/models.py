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
    reply_to_author_id: str = ""
    reply_to_username: str = ""
    reply_level: int = 0
    root_post_author_id: str = ""
    root_post_author_username: str = ""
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
    reply_level: int = 0
    reply_to_author_id: str = ""
    reply_to_author_username: str = ""
    root_post_author_id: str = ""
    root_post_author_username: str = ""
    fetched_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def to_dict(self) -> dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class Repost:
    """A repost entry: the original post plus who reposted it and when.

    Field names mirror Post for the original content (id/shortcode/text/
    username/permalink/timestamp/engagement), with repost_* fields describing
    the repost action itself.
    """

    repost_id: str = ""
    repost_shortcode: str = ""
    reposter_id: str = ""
    reposter_username: str = ""
    reposted_at: dt.datetime | None = None
    post: Post = field(default_factory=Post)

    def to_dict(self) -> dict[str, Any]:
        data = self.post.to_dict()
        data.update(
            _clean(
                {
                    "repost_id": self.repost_id,
                    "repost_shortcode": self.repost_shortcode,
                    "reposter_id": self.reposter_id,
                    "reposted_by": self.reposter_username,
                    "reposted_at": self.reposted_at,
                }
            )
        )
        return data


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
        parent_id=parent_id or post.reply_to_id or root_id,
        root_id=root_id or post.reply_to_id,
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
        reply_level=post.reply_level,
        reply_to_author_id=post.reply_to_author_id,
        reply_to_author_username=post.reply_to_username,
        root_post_author_id=post.root_post_author_id,
        root_post_author_username=post.root_post_author_username,
    )


def build_conversation(post: Post, replies: list[Reply]) -> dict[str, Any]:
    """Nest replies under their parent post/reply while preserving source order."""
    post_data = post.to_dict()
    nodes: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []
    for reply in replies:
        data = reply.to_dict()
        data["replies"] = []
        nodes[reply.id] = data
        ordered.append(data)

    root_replies: list[dict[str, Any]] = []
    for data in ordered:
        parent_id = str(data.get("parent_id") or post.id)
        parent = nodes.get(parent_id)
        if parent is None:
            if parent_id != post.id:
                data["orphaned_parent_id"] = parent_id
            root_replies.append(data)
        else:
            parent["replies"].append(data)

    def set_depth(nodes_: list[dict[str, Any]], depth: int) -> None:
        nonlocal max_depth
        for node in nodes_:
            node["depth"] = depth
            max_depth = max(max_depth, depth)
            set_depth(node["replies"], depth + 1)

    max_depth = 0
    set_depth(root_replies, 1)

    source_reply_count = int(post.reply_count or 0)
    fetched = len(replies)
    coverage = "partial" if source_reply_count > fetched else ("unknown" if not source_reply_count else "complete")
    return {
        "type": "conversation",
        "post": post_data,
        "replies": root_replies,
        "meta": {
            "root_id": post.id,
            "fetched_replies": fetched,
            "source_reply_count": source_reply_count,
            "coverage": coverage,
            "max_depth": max_depth,
        },
    }

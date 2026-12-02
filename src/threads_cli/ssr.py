"""Parsers for the server-rendered HTML Threads serves to crawlers.

A crawler-rendered page carries og: meta tags plus <script
type="application/json"> blocks whose decoded JSON holds the user object,
thread_items[].post records, the single-post media object, direct_replies,
and search results.
"""

from __future__ import annotations

import html as html_mod
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from .identifiers import post_url, profile_url
from .models import Post, Profile, Repost, SearchResult

OG_RE1 = re.compile(r'<meta[^>]+property="og:([a-z_:]+)"[^>]+content="([^"]*)"')
OG_RE2 = re.compile(r'<meta[^>]+content="([^"]*)"[^>]+property="og:([a-z_:]+)"')
SJS_RE = re.compile(r'<script type="application/json"[^>]*>(.*?)</script>', re.DOTALL)
AT_HANDLE_RE = re.compile(r"@([A-Za-z0-9._]+)")
COUNT_RE = re.compile(r"([0-9][0-9.,]*)\s*([KkMm]?)\s*(\w+)")

MEDIA_TYPES = {1: "IMAGE", 2: "VIDEO", 8: "CAROUSEL_ALBUM"}
MAX_DEPTH = 30


def og_meta(page: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in OG_RE1.finditer(page):
        out[m.group(1)] = html_mod.unescape(m.group(2))
    for m in OG_RE2.finditer(page):
        out.setdefault(m.group(2), html_mod.unescape(m.group(1)))
    return out


def json_blocks(page: str) -> Iterator[Any]:
    for m in SJS_RE.finditer(page):
        raw = html_mod.unescape(m.group(1)).strip()
        if not raw:
            continue
        try:
            yield json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            continue


def walk(node: Any, depth: int = 0) -> Iterator[Any]:
    if depth > MAX_DEPTH:
        return
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from walk(v, depth + 1)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v, depth + 1)


def find_key(node: Any, key: str, depth: int = 0) -> Any:
    """Depth-first search for the first dict value stored under `key`."""
    if depth > MAX_DEPTH:
        return None
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for v in node.values():
            r = find_key(v, key, depth + 1)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = find_key(v, key, depth + 1)
            if r is not None:
                return r
    return None


# ── value helpers ─────────────────────────────────────────


def as_str(v: Any) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float)):
        return str(int(v))
    return ""


def as_int(v: Any) -> int:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        try:
            return int(float(v))
        except ValueError:
            return 0
    return 0


def as_float(v: Any) -> float:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return 0.0
    return 0.0


def _ts(v: Any) -> datetime | None:
    t = as_float(v)
    if t <= 0:
        return None
    return datetime.fromtimestamp(t, tz=UTC)


def _largest_image(d: dict) -> str:
    iv = d.get("image_versions2")
    if isinstance(iv, dict):
        cands = iv.get("candidates") or []
        best, best_score = "", -1
        for c in cands:
            if not isinstance(c, dict):
                continue
            score = as_int(c.get("width")) * as_int(c.get("height")) or as_int(c.get("height"))
            if score > best_score and c.get("url"):
                best, best_score = c["url"], score
        if best:
            return best
    return ""


def _video_url(d: dict) -> str:
    versions = d.get("video_versions") or []
    best, best_score = "", -1
    for v in versions:
        if not isinstance(v, dict) or not v.get("url"):
            continue
        score = as_int(v.get("width")) * as_int(v.get("height"))
        if score >= best_score:
            best, best_score = v["url"], score
    return best


def _carousel_urls(d: dict) -> list[str]:
    out = []
    for item in d.get("carousel_media") or []:
        if not isinstance(item, dict):
            continue
        url = _video_url(item) or _largest_image(item)
        if url:
            out.append(url)
    return out


def _fragment_text(tpi: dict) -> tuple[str, list[dict]]:
    """Fallback text and outbound links from text_post_app_info.text_fragments."""
    tf = tpi.get("text_fragments")
    if not isinstance(tf, dict):
        return "", []
    parts, links = [], []
    for frag in tf.get("fragments") or []:
        if not isinstance(frag, dict):
            continue
        if frag.get("plaintext"):
            parts.append(frag["plaintext"])
        lf = frag.get("link_fragment")
        if isinstance(lf, dict) and lf.get("uri"):
            links.append({"text": as_str(lf.get("display_text")) or frag.get("plaintext", ""), "url": lf["uri"]})
    return "".join(parts), links


def is_post_like(d: Any) -> bool:
    return (
        isinstance(d, dict)
        and bool(d.get("pk") or d.get("id"))
        and isinstance(d.get("user"), dict)
        and ("caption" in d or "text_post_app_info" in d or "media_type" in d)
    )


def parse_post(d: dict) -> Post | None:
    if not is_post_like(d):
        return None
    p = Post(id=as_str(d.get("pk") or d.get("id")))
    p.shortcode = as_str(d.get("code"))
    caption = d.get("caption")
    if isinstance(caption, dict):
        p.text = as_str(caption.get("text"))
    p.timestamp = _ts(d.get("taken_at"))
    p.like_count = as_int(d.get("like_count"))

    mt = as_int(d.get("media_type"))
    p.media_type = MEDIA_TYPES.get(mt, "TEXT_POST")
    if mt == 1:
        url = _largest_image(d)
        p.media_urls = [url] if url else []
    elif mt == 2:
        url = _video_url(d)
        p.media_urls = [url] if url else []
    elif mt == 8:
        p.media_urls = _carousel_urls(d)
    p.has_media = bool(p.media_urls)

    user = d.get("user") or {}
    p.username = as_str(user.get("username"))
    p.user_id = as_str(user.get("pk") or user.get("id"))
    if "is_verified" in user:
        p.user_verified = bool(user.get("is_verified"))

    tpi = d.get("text_post_app_info")
    tpi = tpi if isinstance(tpi, dict) else {}
    if not p.text:
        p.text, p.links = _fragment_text(tpi)
    else:
        _, p.links = _fragment_text(tpi)
    p.reply_count = as_int(tpi.get("direct_reply_count"))
    p.repost_count = as_int(tpi.get("repost_count"))
    p.quote_count = as_int(tpi.get("quote_count"))
    p.reshare_count = as_int(tpi.get("reshare_count"))

    share = tpi.get("share_info") if isinstance(tpi.get("share_info"), dict) else {}
    quoted = share.get("quoted_post")
    if isinstance(quoted, dict):
        p.is_quote_post = True
        p.quoted_post_id = as_str(quoted.get("pk") or quoted.get("id"))
    elif tpi.get("is_quote_post") is not None:
        p.is_quote_post = bool(tpi.get("is_quote_post"))

    reply_to = tpi.get("reply_to_author")
    if isinstance(reply_to, dict):
        p.is_reply = True
        p.reply_to_author_id = as_str(reply_to.get("pk") or reply_to.get("id"))
        p.reply_to_username = as_str(reply_to.get("username"))
    p.reply_to_id = as_str(tpi.get("reply_to_post_id"))
    if tpi.get("is_reply"):
        p.is_reply = True
    if p.reply_to_id or p.reply_to_author_id:
        p.is_reply = True
    p.reply_level = as_int(tpi.get("reply_level"))

    root_author = tpi.get("root_post_author")
    if isinstance(root_author, dict):
        p.root_post_author_id = as_str(root_author.get("pk") or root_author.get("id"))
        p.root_post_author_username = as_str(root_author.get("username"))

    if p.shortcode and p.username:
        p.permalink = post_url(p.username, p.shortcode)
    return p


# ── page parsers ──────────────────────────────────────────


def parse_profile_ssr(page: str, handle: str) -> Profile | None:
    og = og_meta(page)
    username = handle
    name = ""
    if og.get("title"):
        title = og["title"]
        if "(" in title:
            name = title.split("(", 1)[0].strip()
        m = AT_HANDLE_RE.search(title)
        if m:
            username = m.group(1)
    biography = og.get("description", "")
    pic = og.get("image", "")
    followers = following = 0
    if biography:
        followers, following = _og_counts(biography)

    prof = Profile(
        username=username,
        name=name,
        biography=biography,
        profile_pic_url=pic,
        follower_count=followers,
        following_count=following,
        url=profile_url(username) if username else "",
    )

    for block in json_blocks(page):
        raw = json.dumps(block)
        if "follower_count" not in raw or "biography" not in raw:
            continue
        for node in walk(block):
            if (
                isinstance(node, dict)
                and "username" in node
                and "follower_count" in node
                and "biography" in node
            ):
                _merge_profile(prof, node)
                break
        else:
            continue
        break

    # A real profile page always embeds the user object with a numeric pk.
    # Without it we are looking at the logged-out wall for a handle that does
    # not resolve, so treat it as not found rather than returning boilerplate.
    if not prof.username or not prof.id:
        return None
    return prof


def _merge_profile(p: Profile, u: dict) -> None:
    p.id = as_str(u.get("pk") or u.get("id")) or p.id
    p.username = as_str(u.get("username")) or p.username
    p.name = as_str(u.get("full_name")) or p.name
    p.biography = as_str(u.get("biography")) or p.biography
    p.profile_pic_url = as_str(u.get("profile_pic_url")) or p.profile_pic_url
    p.is_verified = bool(u.get("is_verified"))
    if as_int(u.get("follower_count")):
        p.follower_count = as_int(u.get("follower_count"))
    if as_int(u.get("following_count")):
        p.following_count = as_int(u.get("following_count"))
    if u.get("text_post_app_is_private"):
        p.is_private = True
    if u.get("is_threads_only_user"):
        p.is_threads_only_user = True
    hd = u.get("hd_profile_pic_versions") or []
    if isinstance(hd, list) and hd and isinstance(hd[0], dict) and hd[0].get("url"):
        p.profile_pic_url = hd[0]["url"]
    links = u.get("bio_links") or u.get("bio_links_with_urls") or []
    if isinstance(links, list):
        p.bio_links = [
            {"title": as_str(l.get("title")), "url": as_str(l.get("url"))}
            for l in links
            if isinstance(l, dict) and l.get("url")
        ]
    if p.username:
        p.url = profile_url(p.username)


def _og_counts(desc: str) -> tuple[int, int]:
    followers = following = 0
    for m in COUNT_RE.finditer(desc):
        num, suffix, word = m.group(1), m.group(2).upper(), m.group(3).lower()
        try:
            val = float(num.replace(",", ""))
        except ValueError:
            continue
        if suffix == "K":
            val *= 1_000
        elif suffix == "M":
            val *= 1_000_000
        if "follower" in word:
            followers = int(val)
        elif "following" in word:
            following = int(val)
    return followers, following


def collect_thread_items(block: Any) -> list[dict]:
    """All post dicts under any thread_items arrays, in document order."""
    out: list[dict] = []
    for node in walk(block):
        if isinstance(node, dict) and isinstance(node.get("thread_items"), list):
            for item in node["thread_items"]:
                if isinstance(item, dict) and isinstance(item.get("post"), dict):
                    out.append(item["post"])
    return out


def collect_post_like(block: Any) -> list[dict]:
    """Generic fallback: every post-shaped dict, deduped by pk, preorder."""
    seen: set[str] = set()
    out: list[dict] = []
    for node in walk(block):
        if is_post_like(node):
            key = as_str(node.get("pk") or node.get("id"))
            if key and key not in seen:
                seen.add(key)
                out.append(node)
    return out


def parse_posts_ssr(page: str) -> list[Post]:
    posts: list[Post] = []
    seen: set[str] = set()
    for block in json_blocks(page):
        raws = collect_thread_items(block)
        if not raws:
            raws = collect_post_like(block)
        for raw in raws:
            p = parse_post(raw)
            if p and p.id and p.id not in seen:
                seen.add(p.id)
                posts.append(p)
    return posts


def _reposted_original(post_raw: dict) -> dict | None:
    """The original post embedded in a repost wrapper's share_info."""
    tpi = post_raw.get("text_post_app_info")
    if not isinstance(tpi, dict):
        return None
    share = tpi.get("share_info")
    if not isinstance(share, dict):
        return None
    rp = share.get("reposted_post")
    return rp if isinstance(rp, dict) else None


def parse_reposts_ssr(page: str) -> list[Repost]:
    """Repost history from /@handle/reposts.

    Each thread_items entry is a wrapper post authored by the reposter; the
    original post lives at text_post_app_info.share_info.reposted_post.
    """
    out: list[Repost] = []
    seen: set[str] = set()
    for block in json_blocks(page):
        raws = collect_thread_items(block)
        if not raws:
            raws = collect_post_like(block)
        for raw in raws:
            original_raw = _reposted_original(raw)
            if original_raw is None:
                continue
            post = parse_post(original_raw)
            if post is None or not post.id:
                continue
            wrapper_user = raw.get("user") if isinstance(raw.get("user"), dict) else {}
            reposter_username = as_str(wrapper_user.get("username"))
            repost_id = as_str(raw.get("pk") or raw.get("id"))
            dedupe_key = repost_id or f"{reposter_username}:{post.id}"
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            out.append(
                Repost(
                    repost_id=repost_id,
                    repost_shortcode=as_str(raw.get("code")),
                    reposter_id=as_str(wrapper_user.get("pk") or wrapper_user.get("id")),
                    reposter_username=reposter_username,
                    reposted_at=_ts(raw.get("taken_at")),
                    post=post,
                )
            )
    return out


def parse_post_page(page: str) -> tuple[Post | None, list[Post]]:
    """Return (main post, replies) from a single-post page."""
    main_raw: dict | None = None
    media_candidates: list[dict] = []
    reply_raws: list[dict] = []
    all_raws: list[dict] = []

    for block in json_blocks(page):
        for node in walk(block):
            if isinstance(node, dict):
                media = node.get("media")
                if is_post_like(media):
                    media_candidates.append(media)
                dr = node.get("direct_replies")
                if isinstance(dr, dict):
                    for edge in dr.get("edges") or []:
                        posts = ((edge or {}).get("node") or {}).get("posts") or {}
                        for pe in posts.get("edges") or []:
                            r = (pe or {}).get("node")
                            if is_post_like(r):
                                reply_raws.append(r)
        raws = collect_thread_items(block) or collect_post_like(block)
        all_raws.extend(raws)

    if media_candidates:
        # Pages embed a skeleton "media" stub before the full post object;
        # prefer the candidate carrying a shortcode/caption.
        main_raw = next(
            (m for m in media_candidates if m.get("code") or m.get("caption")),
            media_candidates[0],
        )

    if main_raw is None:
        # Generic fallback: first post-like dict in document order is the main
        # post (preorder puts the post before its quoted_post child).
        candidates = []
        for block in json_blocks(page):
            candidates.extend(collect_post_like(block))
        seen: set[str] = set()
        uniq = []
        for r in candidates:
            k = as_str(r.get("pk") or r.get("id"))
            if k and k not in seen:
                seen.add(k)
                uniq.append(r)
        main_raw = uniq[0] if uniq else None
        extra = [r for r in uniq[1:] if _is_reply_raw(r)]
    else:
        seen_ids = {as_str(main_raw.get("pk") or main_raw.get("id"))}
        extra = [
            r
            for r in all_raws
            if as_str(r.get("pk") or r.get("id")) not in seen_ids
            and r is not main_raw
            and _is_reply_raw(r)
        ]

    main = parse_post(main_raw) if main_raw else None
    replies: list[Post] = []
    seen: set[str] = set()
    for raw in reply_raws + extra:
        p = parse_post(raw)
        if p and p.id and p.id != (main.id if main else "") and p.id not in seen:
            seen.add(p.id)
            replies.append(p)
    return main, replies


def _is_reply_raw(d: dict) -> bool:
    tpi = d.get("text_post_app_info")
    if not isinstance(tpi, dict):
        return False
    return bool(tpi.get("is_reply")) or isinstance(tpi.get("reply_to_author"), dict)


def parse_search_page(page: str, query: str, search_type: str = "") -> list[SearchResult]:
    seen: set[str] = set()
    out: list[SearchResult] = []
    for block in json_blocks(page):
        raws = collect_thread_items(block)
        if not raws:
            raws = collect_post_like(block)
        for raw in raws:
            p = parse_post(raw)
            if not p or not p.id or p.id in seen:
                continue
            seen.add(p.id)
            out.append(
                SearchResult(
                    id=p.id,
                    query=query,
                    text=p.text,
                    username=p.username,
                    permalink=p.permalink,
                    timestamp=p.timestamp,
                    media_type=p.media_type if p.has_media else "",
                    is_reply=p.is_reply,
                    is_quote_post=p.is_quote_post,
                    search_type=search_type,
                )
            )
    return out


def page_info(page: str) -> dict | None:
    for block in json_blocks(page):
        pi = find_key(block, "page_info")
        if isinstance(pi, dict) and (pi.get("end_cursor") or pi.get("has_next_page")):
            return pi
    return None


def is_login_wall(page: str) -> bool:
    s = page.lower()
    return (
        "log in to threads" in s
        or "log in to see" in s
        or "you must log in to continue" in s
        or "this account is private" in s
    )


def is_error_shell(page: str) -> bool:
    s = page.lower()
    return (
        "sorry, this page isn't available" in s
        or "the link you followed may be broken" in s
        or "page not found" in s
    )

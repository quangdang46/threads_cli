"""HTTP client for the anonymous Threads crawler surface."""

from __future__ import annotations

import hashlib
import json as json_mod
import logging
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import requests

from . import ssr
from .errors import (
    LoginWallError,
    NetworkError,
    NotFoundError,
    RateLimitError,
    ThreadsError,
    UsageError,
)
from .identifiers import classify, pk_to_shortcode, post_url
from .models import (
    WEB_BASE,
    OEmbedResult,
    Post,
    Profile,
    Reply,
    Repost,
    SearchResult,
    build_conversation,
    reply_from_post,
)

log = logging.getLogger("threads_cli")

CRAWLER_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
OEMBED_URL = "https://graph.threads.com/v1.0/oembed"
ENDPOINTS = {
    "web": WEB_BASE,
    "oembed": OEMBED_URL,
}


@dataclass
class Config:
    delay: float = 1.0
    retries: int = 4
    timeout: float = 30.0
    user_agent: str = CRAWLER_UA
    proxy: str = ""
    lang: str = "en-US"
    cache_dir: str = ""
    no_cache: bool = False
    cache_ttl: float = 3600.0
    verbose: int = 0
    data_dir: str = ""

    def log(self, level: int, msg: str, *args: Any) -> None:
        if self.verbose >= level:
            log.info(msg, *args)


class Cache:
    """On-disk blob cache keyed by sha256(url), two-char prefix dirs."""

    def __init__(self, root: str | Path, ttl: float = 3600.0, enabled: bool = True):
        self.root = Path(root)
        self.ttl = ttl
        self.enabled = enabled

    def _path(self, url: str) -> Path:
        key = hashlib.sha256(url.encode()).hexdigest()
        return self.root / key[:2] / key[2:]

    def get(self, url: str) -> bytes | None:
        if not self.enabled:
            return None
        p = self._path(url)
        try:
            if time.time() - p.stat().st_mtime > self.ttl:
                return None
            return p.read_bytes()
        except OSError:
            return None

    def put(self, url: str, body: bytes) -> None:
        if not self.enabled:
            return
        p = self._path(url)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
        except OSError:
            pass

    def clear(self) -> int:
        if not self.root.exists():
            return 0
        n = sum(1 for _ in self.root.rglob("*") if _.is_file())
        import shutil

        shutil.rmtree(self.root, ignore_errors=True)
        return n


def default_cache_dir() -> str:
    import os

    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return str(Path(base) / "threads_cli")


def default_data_dir() -> str:
    import os

    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return str(Path(base) / "threads_cli")


class Client:
    def __init__(self, config: Config | None = None):
        self.cfg = config or Config()
        if not self.cfg.cache_dir:
            self.cfg.cache_dir = default_cache_dir()
        if not self.cfg.data_dir:
            self.cfg.data_dir = default_data_dir()
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": self.cfg.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": f"{self.cfg.lang},{self.cfg.lang.split('-')[0]};q=0.9",
            }
        )
        if self.cfg.proxy:
            self.session.proxies = {"http": self.cfg.proxy, "https": self.cfg.proxy}
        self.cache = Cache(self.cfg.cache_dir, self.cfg.cache_ttl, not self.cfg.no_cache)
        self._lock = threading.Lock()
        self._last_req = 0.0
        self.access_mode = "anonymous"

    @property
    def config(self) -> Config:
        return self.cfg

    # ── transport ──────────────────────────────────────────

    def _rate_limit(self) -> None:
        if self.cfg.delay <= 0:
            return
        with self._lock:
            wait = self.cfg.delay - (time.time() - self._last_req)
            if wait > 0:
                time.sleep(wait)
            self._last_req = time.time()

    def get_bytes(self, url: str, accept: str | None = None) -> bytes:
        url = url.replace("threads.net", "threads.com")
        cached = self.cache.get(url)
        if cached is not None:
            self.cfg.log(2, "cache hit %s", url)
            self._check_wall(cached, url)
            return cached
        body = self._fetch(url, accept)
        self._check_wall(body, url)
        self.cache.put(url, body)
        return body

    def get_html(self, url: str) -> str:
        return self.get_bytes(url).decode("utf-8", errors="replace")

    def get_json(self, url: str) -> Any:
        body = self.get_bytes(url, accept="application/json")
        try:
            return json_mod.loads(body)
        except json_mod.JSONDecodeError as e:
            raise ThreadsError(f"invalid JSON from {url}: {e}") from e

    def get_raw(self, url: str) -> bytes:
        return self.get_bytes(url)

    def _fetch(self, url: str, accept: str | None = None) -> bytes:
        retries = max(1, self.cfg.retries)
        last_err: Exception | None = None
        for attempt in range(1, retries + 1):
            self._rate_limit()
            headers = {"Accept": accept} if accept else None
            try:
                resp = self.session.get(url, timeout=self.cfg.timeout, headers=headers)
            except requests.RequestException as e:
                last_err = e
                self.cfg.log(1, "request error %s (attempt %d): %s", url, attempt, e)
                if attempt < retries:
                    time.sleep(self._backoff(attempt))
                continue
            code = resp.status_code
            body = resp.content
            if code == 404:
                raise NotFoundError(f"not found (HTTP 404): {url}")
            if code in (429, 503):
                if attempt == retries:
                    raise RateLimitError(f"rate limited (HTTP {code}) after {retries} attempts")
                time.sleep(self._backoff(attempt) * 3)
                continue
            if code >= 500:
                if attempt == retries:
                    raise NetworkError(f"server error HTTP {code} for {url}")
                time.sleep(self._backoff(attempt))
                continue
            if code >= 400:
                text = body[:200].decode("utf-8", errors="replace").lower()
                if "log in" in text or "private" in text:
                    raise LoginWallError()
                raise ThreadsError(f"HTTP {code} for {url}")
            return body
        raise NetworkError(f"request failed after {retries} attempts: {last_err}")

    @staticmethod
    def _backoff(attempt: int) -> float:
        return attempt * 1.0 + random.uniform(0, 0.5)

    @staticmethod
    def _check_wall(body: bytes, url: str) -> None:
        sample = body[:200_000].decode("utf-8", errors="replace")
        if ssr.is_login_wall(sample):
            raise LoginWallError(f"login wall for {url}: content requires authentication")
        if ssr.is_error_shell(sample):
            raise NotFoundError(f"error page for {url}: content may be unavailable or private")

    # ── API methods ────────────────────────────────────────

    def _handle_or_error(self, target: str) -> str:
        ident = classify(target)
        if ident.kind != "profile" or not ident.handle:
            raise UsageError(f"could not read a handle from {target!r}")
        return ident.handle

    def _post_url_or_error(self, target: str) -> str:
        ident = classify(target)
        if ident.kind != "post":
            raise UsageError(f"not a post: {target!r}")
        if ident.url:
            return ident.url
        if ident.handle and ident.shortcode:
            return post_url(ident.handle, ident.shortcode)
        if ident.shortcode:
            return f"{WEB_BASE}/t/{ident.shortcode}"
        if ident.pk:
            code = pk_to_shortcode(ident.pk)
            if code:
                return f"{WEB_BASE}/t/{code}"
        raise UsageError(f"need a full post URL (handle and shortcode) for {target!r}")

    def profile(self, target: str) -> Profile:
        handle = self._handle_or_error(target)
        page = self.get_html(f"{WEB_BASE}/@{handle}")
        prof = ssr.parse_profile_ssr(page, handle)
        if prof is None:
            raise NotFoundError(f"profile @{handle} not found or not public")
        return prof

    def profile_posts(self, target: str, limit: int = 0, replies_only: bool = False) -> list[Post]:
        handle = self._handle_or_error(target)
        suffix = "/replies" if replies_only else ""
        page = self.get_html(f"{WEB_BASE}/@{handle}{suffix}")
        posts = ssr.parse_posts_ssr(page)
        if replies_only:
            posts = [p for p in posts if p.is_reply]
        else:
            posts = [p for p in posts if not p.is_reply]
        return posts[:limit] if limit > 0 else posts

    def post(self, target: str) -> Post:
        url = self._post_url_or_error(target)
        page = self.get_html(url)
        main, _ = ssr.parse_post_page(page)
        if main is None:
            raise NotFoundError(f"post not found: {target}")
        return main

    def _post_page(self, target: str) -> tuple[str, Post, list[Post]]:
        url = self._post_url_or_error(target)
        page = self.get_html(url)
        main, replies = ssr.parse_post_page(page)
        if main is None:
            raise NotFoundError(f"post not found: {target}")
        return url, main, replies

    def post_replies(self, target: str, limit: int = 0) -> list[Reply]:
        _, main, replies = self._post_page(target)
        out = []
        for reply in replies:
            parent_id = reply.reply_to_id or main.id
            out.append(reply_from_post(reply, parent_id, main.id))
        return out[:limit] if limit > 0 else out

    def post_conversation(self, target: str, limit: int = 0) -> dict[str, Any]:
        _, main, replies = self._post_page(target)
        reply_objs = []
        for reply in replies:
            parent_id = reply.reply_to_id or main.id
            reply_objs.append(reply_from_post(reply, parent_id, main.id))
        if limit > 0:
            reply_objs = reply_objs[:limit]
        return build_conversation(main, reply_objs)

    def post_raw(self, target: str) -> bytes:
        url = self._post_url_or_error(target)
        return self.get_bytes(url)

    def search(self, query: str, search_type: str = "", limit: int = 0) -> list[SearchResult]:
        params = {"q": query, "serp_type": "default"}
        if search_type in ("recent", "top"):
            params["filter"] = search_type
        url = f"{WEB_BASE}/search?{urlencode(params)}"
        page = self.get_html(url)
        results = ssr.parse_search_page(page, query, search_type)
        return results[:limit] if limit > 0 else results

    def oembed(self, target: str) -> OEmbedResult:
        ident = classify(target)
        url = ident.url if ident.url.startswith("http") else ""
        if not url and ident.kind == "post" and ident.shortcode:
            url = f"{WEB_BASE}/t/{ident.shortcode}"
        if not url:
            raise UsageError(f"oEmbed needs a post URL or shortcode: {target!r}")
        api = f"{OEMBED_URL}?url={quote(url, safe='')}"
        data = self.get_json(api)
        if not isinstance(data, dict):
            raise ThreadsError("unexpected oEmbed response")
        return OEmbedResult(
            url=url,
            type=str(data.get("type", "")),
            version=str(data.get("version", "")),
            html=str(data.get("html", "")),
            provider_name=str(data.get("provider_name", "")),
            provider_url=str(data.get("provider_url", "")),
            width=ssr.as_int(data.get("width")),
        )

    def profile_replies(self, target: str, limit: int = 0) -> list[Post]:
        return self.profile_posts(target, limit, replies_only=True)

    def profile_reposts(self, target: str, limit: int = 0) -> list[Repost]:
        """Posts the profile owner has reposted, newest first (anonymous window)."""
        handle = self._handle_or_error(target)
        page = self.get_html(f"{WEB_BASE}/@{handle}/reposts")
        reposts = ssr.parse_reposts_ssr(page)
        return reposts[:limit] if limit > 0 else reposts


ThreadsClient = Client

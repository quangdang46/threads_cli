"""Classify handles, URLs, shortcodes and numeric ids into a typed Identity."""

from __future__ import annotations

import re

from .models import WEB_BASE, Identity

_HANDLE_RE = re.compile(r"^@?([A-Za-z0-9._]{1,40})$")
_SHORTCODE_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_NUMERIC_RE = re.compile(r"^\d{5,25}$")
_POST_PATH_RE = re.compile(r"/@?([A-Za-z0-9._]+)/post/([A-Za-z0-9_-]+)")
_HANDLE_PATH_RE = re.compile(r"/@([A-Za-z0-9._]+)")
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def profile_url(handle: str) -> str:
    return f"{WEB_BASE}/@{handle}"


def post_url(handle: str, code: str) -> str:
    if not handle:
        return ""
    return f"{WEB_BASE}/@{handle}/post/{code}"


def classify(raw: str) -> Identity:
    s = (raw or "").strip()
    if not s:
        return Identity()
    if _looks_like_url(s):
        return _classify_url(s)
    if _NUMERIC_RE.match(s):
        return Identity(kind="post", pk=s)
    if _SHORTCODE_RE.match(s):
        return Identity(kind="post", shortcode=s)
    if _HANDLE_RE.match(s):
        h = s.lstrip("@")
        return Identity(kind="profile", handle=h, url=profile_url(h))
    if re.match(r"^[A-Za-z0-9_-]{6,20}$", s):
        return Identity(kind="post", shortcode=s)
    return Identity()


def _looks_like_url(s: str) -> bool:
    return (
        "threads.net" in s
        or "threads.com" in s
        or s.startswith(("http://", "https://"))
    )


def _classify_url(raw: str) -> Identity:
    u = raw.replace("threads.net", "threads.com")
    m = _POST_PATH_RE.search(u)
    if m:
        handle, code = m.group(1).lstrip("@"), m.group(2)
        return Identity(kind="post", handle=handle, shortcode=code, url=post_url(handle, code))
    m = _HANDLE_PATH_RE.search(u)
    if m:
        handle = m.group(1)
        return Identity(kind="profile", handle=handle, url=profile_url(handle))
    return Identity(kind="unknown", url=u)


def shortcode_to_pk(code: str) -> str:
    n = 0
    for ch in code:
        idx = _ALPHABET.find(ch)
        if idx < 0:
            return ""
        n = n * 64 + idx
    return str(n) if n else ""


def pk_to_shortcode(pk: str) -> str:
    if not pk.isdigit() or int(pk) == 0:
        return ""
    n = int(pk)
    out = []
    while n:
        out.append(_ALPHABET[n % 64])
        n //= 64
    return "".join(reversed(out))

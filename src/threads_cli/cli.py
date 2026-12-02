"""`threads` command line interface."""

from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

import typer

from . import __version__, output, store
from .client import (
    CRAWLER_UA,
    ENDPOINTS,
    Client,
    Config,
    ThreadsError,
    default_cache_dir,
    default_data_dir,
)
from .identifiers import classify, pk_to_shortcode, shortcode_to_pk

app = typer.Typer(
    name="threads",
    help="Anonymous CLI for public Threads (threads.com) data.",
    no_args_is_help=True,
    add_completion=False,
)

PROFILE_FIELDS = ["id", "username", "name", "biography", "profile_pic_url", "follower_count", "following_count", "is_verified", "is_private", "url", "fetched_at"]
POST_FIELDS = ["id", "shortcode", "text", "media_type", "permalink", "username", "timestamp", "like_count", "reply_count", "repost_count", "quote_count", "is_reply", "reply_to_id", "reply_to_author_id", "reply_to_username", "reply_level", "root_post_author_id", "root_post_author_username", "is_quote_post", "has_media"]
REPLY_FIELDS = ["id", "parent_id", "root_id", "shortcode", "text", "username", "permalink", "timestamp", "like_count", "reply_count", "reply_level", "reply_to_author_id", "reply_to_author_username", "root_post_author_id", "root_post_author_username"]
SEARCH_FIELDS = ["id", "query", "username", "text", "permalink", "timestamp", "media_type", "is_reply"]
REPOST_FIELDS = ["repost_id", "reposted_by", "reposted_at", "id", "shortcode", "text", "username", "permalink", "timestamp", "like_count", "reply_count", "repost_count", "media_type", "has_media"]


_ERROR_CODES = {
    "UsageError": "USAGE",
    "NotFoundError": "NOT_FOUND",
    "LoginWallError": "LOGIN_REQUIRED",
    "RateLimitError": "RATE_LIMITED",
    "NetworkError": "NETWORK",
}


def _error_payload(e: ThreadsError) -> dict:
    return {
        "ok": False,
        "error": {
            "code": _ERROR_CODES.get(type(e).__name__, "UNKNOWN"),
            "message": str(e),
            "exit_code": e.exit_code,
        },
    }


def _err(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ThreadsError as e:
            ctx = next(
                (
                    a
                    for a in (*args, *kwargs.values())
                    if hasattr(a, "obj") and hasattr(a, "command")
                ),
                None,
            )
            fmt = ((ctx.obj or {}).get("output") if ctx else "") or "auto"
            if fmt in ("json", "jsonl"):
                typer.secho(json.dumps(_error_payload(e)), err=True)
            else:
                typer.secho(f"error: {e}", err=True, fg=typer.colors.RED)
            raise typer.Exit(e.exit_code) from e

    return wrapper


def _client(ctx: typer.Context) -> Client:
    c: dict = ctx.obj or {}
    cfg = Config(
        delay=float(c.get("delay", 1.0)),
        retries=int(c.get("retries", 4)),
        timeout=float(c.get("timeout", 30.0)),
        user_agent=c.get("user_agent") or CRAWLER_UA,
        proxy=c.get("proxy") or "",
        lang=c.get("lang") or "en-US",
        cache_dir=default_cache_dir(),
        no_cache=bool(c.get("no_cache")),
        cache_ttl=float(c.get("cache_ttl", 3600.0)),
        verbose=int(c.get("verbose", 0)),
    )
    return Client(cfg)


def _emit(ctx: typer.Context, rows, default_fields=None, fmt: str | None = None) -> None:
    c: dict = ctx.obj or {}
    fields = output.parse_fields(c.get("fields")) or default_fields
    if isinstance(rows, dict):
        rows = [rows]
    text = output.render(
        rows,
        fmt=fmt or c.get("output", "auto"),
        fields=fields,
        no_header=bool(c.get("no_header")),
        template=c.get("template"),
    )
    if not text:
        return
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(text.encode("utf-8") + b"\n")
        buffer.flush()
    else:
        typer.echo(text)


@app.callback()
def main(
    ctx: typer.Context,
    output_format: str = typer.Option(
        "auto", "-o", "--output", help="auto|table|json|jsonl|csv|tsv|yaml|url|raw"
    ),
    fields: str | None = typer.Option(None, "--fields", help="comma-separated fields"),
    no_header: bool = typer.Option(False, "--no-header", help="omit header row"),
    template: str | None = typer.Option(None, "--template", help="row template with {{field}}"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max rows"),
    delay: float = typer.Option(1.0, "--delay", help="min seconds between HTTP requests"),
    retries: int = typer.Option(4, "--retries", help="HTTP retries per request"),
    timeout: float = typer.Option(30.0, "--timeout", help="HTTP timeout seconds"),
    no_cache: bool = typer.Option(False, "--no-cache", help="disable the on-disk cache"),
    cache_ttl: float = typer.Option(3600.0, "--cache-ttl", help="cache TTL seconds"),
    lang: str = typer.Option("en-US", "--lang", help="Accept-Language"),
    proxy: str | None = typer.Option(None, "--proxy", help="HTTP(S) proxy URL"),
    user_agent: str | None = typer.Option(None, "--user-agent", help="override User-Agent"),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="suppress non-data output"),
    verbose: int = typer.Option(0, "-v", "--verbose", count=True, help="verbosity"),
):
    ctx.obj = {
        "output": output_format,
        "fields": fields,
        "no_header": no_header,
        "template": template,
        "limit": limit,
        "delay": delay,
        "retries": retries,
        "timeout": timeout,
        "no_cache": no_cache,
        "cache_ttl": cache_ttl,
        "lang": lang,
        "proxy": proxy,
        "user_agent": user_agent,
        "quiet": quiet,
        "verbose": verbose,
    }


def _limit(ctx: typer.Context, rows, limit: int | None = None):
    n = limit if limit is not None else (ctx.obj or {}).get("limit")
    return rows[:n] if n else rows


def _reply_context_rows(client: Client, posts) -> list[dict]:
    rows = []
    for post in posts:
        data = post.to_dict()
        parent_id = data.get("reply_to_id")
        data["context_post"] = None
        if parent_id:
            try:
                data["context_post"] = client.post(parent_id).to_dict()
            except ThreadsError as e:
                data["context_error"] = str(e)
        rows.append(data)
    return rows


# ── profile / feed ─────────────────────────────────────────


@app.command()
@_err
def profile(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="handle, @handle or profile URL"),
    posts: bool = typer.Option(False, "--posts", help="stream recent posts instead"),
    replies: bool = typer.Option(False, "--replies", help="stream the profile replies feed"),
    reposts: bool = typer.Option(False, "--reposts", help="stream the profile repost history"),
    activity: bool = typer.Option(False, "--activity", help="stream posts and replies together"),
    context: bool = typer.Option(False, "--context", help="with --replies, fetch each parent post"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max rows"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    if activity:
        rows = []
        for kind, items in (
            ("post", client.profile_posts(target, replies_only=False)),
            ("reply", client.profile_posts(target, replies_only=True)),
        ):
            for item in items:
                data = item.to_dict()
                data["activity_type"] = kind
                rows.append(data)
        rows.sort(key=lambda row: row.get("timestamp") or "", reverse=True)
        _emit(ctx, _limit(ctx, rows, limit), POST_FIELDS + ["activity_type"])
        return
    if reposts:
        rows = client.profile_reposts(target)
        _emit(ctx, (r.to_dict() for r in _limit(ctx, rows, limit)), REPOST_FIELDS)
        return
    if posts or replies:
        rows = list(_limit(ctx, client.profile_posts(target, limit=0, replies_only=replies), limit))
        if context and replies:
            _emit(ctx, _reply_context_rows(client, rows), POST_FIELDS + ["context_post", "context_error"])
        else:
            _emit(ctx, (p.to_dict() for p in rows), POST_FIELDS)
        return
    _emit(ctx, client.profile(target).to_dict(), PROFILE_FIELDS)


@app.command()
@_err
def feed(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="handle, @handle or profile URL"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max rows"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Alias for `profile TARGET --posts`."""
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    rows = client.profile_posts(target)
    _emit(ctx, (p.to_dict() for p in _limit(ctx, rows, limit)), POST_FIELDS)


# ── posts / replies ────────────────────────────────────────


@app.command()
@_err
def post(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="post URL or handle/shortcode"),
    replies: bool = typer.Option(False, "--replies", help="stream replies instead of the post"),
    conversation: bool = typer.Option(False, "--conversation", help="emit the post plus a nested reply tree"),
    raw: bool = typer.Option(False, "--raw", help="dump the raw upstream HTML"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max replies"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    if raw:
        body = client.post_raw(target)
        buffer = getattr(sys.stdout, "buffer", None)
        if buffer is not None:
            buffer.write(body + b"\n")
            buffer.flush()
        else:
            typer.echo(body.decode("utf-8", errors="replace"))
        return
    if conversation:
        n = limit if limit is not None else (ctx.obj or {}).get("limit")
        _emit(ctx, client.post_conversation(target, limit=n or 0))
        return
    if replies:
        rows = client.post_replies(target)
        _emit(ctx, (r.to_dict() for r in _limit(ctx, rows, limit)), REPLY_FIELDS)
        return
    _emit(ctx, client.post(target).to_dict(), POST_FIELDS)


@app.command()
@_err
def replies(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="post URL or handle/shortcode"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max replies"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Stream replies to a post."""
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    rows = client.post_replies(target)
    _emit(ctx, (r.to_dict() for r in _limit(ctx, rows, limit)), REPLY_FIELDS)


@app.command("reposts")
@_err
def reposts_cmd(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="handle, @handle or profile URL"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max reposts"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Posts the profile owner has reposted (original post + repost metadata)."""
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    rows = client.profile_reposts(target)
    _emit(ctx, (r.to_dict() for r in _limit(ctx, rows, limit)), REPOST_FIELDS)


# ── search ─────────────────────────────────────────────────


@app.command()
@_err
def search(
    ctx: typer.Context,
    query: str = typer.Argument(..., help="search keywords"),
    type: str = typer.Option("default", "--type", help="top|recent|default (maps to serp_type)"),
    limit: int | None = typer.Option(None, "-n", "--limit", help="max rows"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    rows = client.search(query, search_type=type)
    _emit(ctx, (r.to_dict() for r in _limit(ctx, rows, limit)), SEARCH_FIELDS)


# ── oembed ─────────────────────────────────────────────────


@app.command()
@_err
def oembed(
    ctx: typer.Context,
    url: str = typer.Argument(..., help="Threads post permalink"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Tokenless oEmbed lookup via graph.threads.com."""
    client = _client(ctx)
    if out:
        ctx.obj["output"] = out
    _emit(ctx, client.oembed(url).to_dict(), fmt=ctx.obj.get("output") or "json")


# ── id ─────────────────────────────────────────────────────


@app.command()
@_err
def id(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="input to classify; '-' reads stdin"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Classify a handle/URL/shortcode/pk offline."""
    if out:
        ctx.obj["output"] = out
    raw = sys.stdin.read() if target == "-" else target
    inputs = [line.strip() for line in raw.splitlines() if line.strip()] or [raw.strip()]
    rows = []
    for value in inputs:
        ident = classify(value)
        d = ident.to_dict()
        if ident.shortcode and not ident.pk:
            d["pk"] = shortcode_to_pk(ident.shortcode)
        if ident.pk and not ident.shortcode:
            d["shortcode"] = pk_to_shortcode(ident.pk)
        rows.append(d)
    _emit(ctx, rows)


# ── db ─────────────────────────────────────────────────────


db_app = typer.Typer(help="Build and query a local SQLite snapshot.", no_args_is_help=True)
app.add_typer(db_app, name="db")


@db_app.command("build")
@_err
def db_build(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="profile or post target"),
    db: str = typer.Option(..., "--db", help="SQLite database path"),
    replies: bool = typer.Option(False, "--replies", help="also store replies"),
    reposts: bool = typer.Option(False, "--reposts", help="also store repost history"),
    limit: int = typer.Option(0, "-n", "--limit", help="max posts/replies (0 = all)"),
):
    client = _client(ctx)
    conn = store.connect(db)
    try:
        ident = classify(target)
        if ident.kind == "post":
            post_obj = client.post(target)
            store.upsert(conn, "posts", store.POST_COLS, post_obj.to_dict())
            n_replies = 0
            if replies:
                rows = client.post_replies(target, limit=limit)
                n_replies = store.insert_many(
                    conn, "replies", store.REPLY_COLS, (r.to_dict() for r in rows)
                )
            typer.echo(f"stored 1 post + {n_replies} replies in {db}")
            return
        if ident.kind == "profile":
            prof = client.profile(target)
            store.upsert(conn, "profiles", store.PROFILE_COLS, prof.to_dict())
            n_reposts = 0
            if reposts:
                rows = client.profile_reposts(target, limit=limit)
                n_reposts = store.insert_many(
                    conn, "reposts", store.REPOST_COLS, (r.to_dict() for r in rows)
                )
            posts = client.profile_posts(target, limit=limit, replies_only=replies)
            store.insert_many(conn, "posts", store.POST_COLS, (p.to_dict() for p in posts))
            typer.echo(
                f"stored profile @{prof.username} + {len(posts)} {'replies' if replies else 'posts'}"
                f" + {n_reposts} reposts in {db}"
            )
            return
        raise ThreadsError(f"cannot build db for {target!r}: not a profile or post", 2)
    finally:
        conn.close()


@db_app.command("query")
@_err
def db_query(
    ctx: typer.Context,
    sql: str = typer.Argument(..., help="SQL query (SELECT ...)"),
    db: str = typer.Option(..., "--db", help="SQLite database path"),
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    if out:
        ctx.obj["output"] = out
    if not Path(db).exists():
        raise ThreadsError(f"database not found: {db}", 2)
    cols, rows = store.query(db, sql)
    data = [dict(zip(cols, r)) for r in rows]
    _emit(ctx, data)


# ── meta commands ──────────────────────────────────────────


@app.command()
def capabilities(
    ctx: typer.Context,
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Describe the anonymous read capabilities available to agents."""
    if out:
        ctx.obj["output"] = out
    _emit(
        ctx,
        {
            "name": "threads-cli",
            "version": __version__,
            "access_mode": "anonymous",
            "core_capabilities": {
                "user_posts": "threads profile TARGET --posts",
                "user_replies": "threads profile TARGET --replies",
                "user_reposts": "threads reposts TARGET",
                "user_activity": "threads profile TARGET --activity",
                "reply_context": "threads profile TARGET --replies --context",
                "post_conversation": "threads post TARGET --conversation",
                "post_replies": "threads post TARGET --replies",
                "search": "threads search QUERY",
            },
            "data_notes": [
                "Replies keep parent_id/root_id and reply context fields.",
                "post --conversation reports coverage as partial when the source reply count exceeds fetched replies.",
                "profile --replies --context attaches the parent post for each reply.",
                "reposts TARGET lists the profile's repost history: original post fields plus repost_id/reposted_by/reposted_at.",
            ],
        },
    )


@app.command()
def whoami(
    ctx: typer.Context,
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    """Report access mode, user agent and endpoints."""
    if out:
        ctx.obj["output"] = out
    c = _client(ctx)
    _emit(
        ctx,
        {
            "access_mode": c.access_mode,
            "user_agent": c.cfg.user_agent,
            "endpoints": ENDPOINTS,
            "cache_dir": c.cfg.cache_dir,
            "data_dir": c.cfg.data_dir,
        },
    )


config_app = typer.Typer(help="Show resolved configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")


@config_app.command("show")
def config_show(
    ctx: typer.Context,
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    if out:
        ctx.obj["output"] = out
    c = _client(ctx)
    cfg = c.cfg
    _emit(
        ctx,
        {
            "delay": cfg.delay,
            "retries": cfg.retries,
            "timeout": cfg.timeout,
            "user_agent": cfg.user_agent,
            "proxy": cfg.proxy,
            "lang": cfg.lang,
            "cache_dir": cfg.cache_dir,
            "no_cache": cfg.no_cache,
            "cache_ttl": cfg.cache_ttl,
            "data_dir": cfg.data_dir,
            "access_mode": c.access_mode,
        },
    )


@config_app.command("path")
def config_path(
    ctx: typer.Context,
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    if out:
        ctx.obj["output"] = out
    _emit(ctx, {"cache_dir": default_cache_dir(), "data_dir": default_data_dir()})


cache_app = typer.Typer(help="Inspect or clear the on-disk cache.", no_args_is_help=True)
app.add_typer(cache_app, name="cache")


@cache_app.command("dir")
def cache_dir(
    ctx: typer.Context,
    out: str | None = typer.Option(None, "-o", "--output", help="output format"),
):
    if out:
        ctx.obj["output"] = out
    c = _client(ctx)
    n = sum(1 for _ in Path(c.cfg.cache_dir).rglob("*") if _.is_file()) if Path(c.cfg.cache_dir).exists() else 0
    _emit(ctx, {"cache_dir": c.cfg.cache_dir, "entries": n, "enabled": not c.cfg.no_cache})


@cache_app.command("clear")
def cache_clear(ctx: typer.Context):
    c = _client(ctx)
    n = c.cache.clear()
    typer.echo(f"cleared {n} cache entries from {c.cfg.cache_dir}")


@app.command()
def version():
    typer.echo(__version__)


if __name__ == "__main__":
    app()

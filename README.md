# threads-cli

`threads` is a command-line client for **public** Threads (threads.com) data.
It reads the server-rendered HTML that Threads serves to crawlers, so it needs
**no login, no API token, and no browser**.

> **Warning:** automated access to Threads may violate Meta's Terms of Service.
> This tool is provided for personal, low-volume use. You are responsible for
> complying with the Terms of Service and applicable law. Use `--delay`,
> `--retries`, and the built-in cache to be polite.

## Install

```sh
uv tool install threads-cli        # or: pipx install threads-cli / pip install threads-cli
```

From a checkout:

```sh
uv sync
uv run threads --help
```

## Quickstart

```sh
threads profile zuck                      # profile record
threads profile zuck --posts -n 5         # recent posts
threads profile zuck --replies -n 10      # replies by zuck across other posts
threads profile zuck --replies --context -n 5 -o json
threads profile zuck --activity -n 10     # posts + replies, newest first
threads feed zuck -n 10 -o jsonl          # posts (jsonl when piped)
threads post 'https://www.threads.com/@zuck/post/DgHQuRJm8lC'
threads post 'https://www.threads.com/@zuck/post/DgHQuRJm8lC' --conversation -o json
threads replies 'https://www.threads.com/@zuck/post/DgHQuRJm8lC' -n 20
threads search "ai" --type top -n 10
threads oembed 'https://www.threads.com/@zuck/post/DgHQuRJm8lC'
threads id 'https://www.threads.com/@zuck/post/DgHQuRJm8lC'
echo '@zuck' | threads id -
threads db build zuck --db zuck.db && threads db query 'SELECT username, text FROM posts LIMIT 5' --db zuck.db
threads whoami
threads config show
threads cache dir && threads cache clear
threads version
```

Global flags (before the subcommand): `-o/--output auto|table|json|jsonl|csv|tsv|yaml|url|raw`,
`--fields a,b,c`, `--no-header`, `--template '{{username}}: {{text}}'`,
`-n/--limit`, `--delay`, `--retries`, `--timeout`, `--no-cache`, `--cache-ttl`,
`--lang`, `--proxy`, `--user-agent`, `-q/--quiet`, `-v/--verbose`.

Output defaults to a table on a TTY and JSON Lines when piped.

Errors always go to **stderr** with a non-zero exit code. With `-o json` or
`-o jsonl`, the error is a structured envelope agents can parse:

```json
{"ok": false, "error": {"code": "NOT_FOUND", "message": "...", "exit_code": 3}}
```

`code` is one of `USAGE` (2), `NOT_FOUND` (3), `LOGIN_REQUIRED` (4),
`RATE_LIMITED` (5), `NETWORK` (6), or `UNKNOWN` (1). stdout stays data-only.

## Commands

| Command | Description |
| --- | --- |
| `profile TARGET` | Profile, or feeds via `--posts`, `--replies`, `--activity`, `--replies --context` |
| `feed TARGET` | Alias for `profile TARGET --posts` |
| `post TARGET` | One post (`--replies`, `--conversation`, `--raw`) |
| `replies TARGET` | Flat reply list visible on a post page |
| `search QUERY` | Public keyword search (`--type top|recent`) |
| `oembed URL` | Tokenless oEmbed via `graph.threads.com` |
| `id INPUT` | Offline classifier for handle/URL/shortcode/pk (`-` = stdin) |
| `db build/query` | SQLite snapshot of profiles/posts/replies |
| `capabilities` | Machine-readable summary of commands and data notes |
| `whoami` | Access mode, user agent, endpoints |
| `config show|path` | Resolved config and XDG paths |
| `cache dir|clear` | Inspect/clear the HTTP cache |
| `version` | Package version |

`TARGET` accepts `handle`, `@handle`, a profile URL, a post permalink, a bare
shortcode, or a numeric pk.

## How it works

- Requests use a crawler User-Agent (`Googlebot`), which makes Threads return
  server-rendered HTML containing `<script type="application/json">` blocks.
- Profiles, post feeds, post pages (including a window of replies), and the
  `/search` page are parsed from those blocks. `oembed` uses the official
  tokenless `graph.threads.com/v1.0/oembed` endpoint.
- Responses are cached on disk under `$XDG_CACHE_HOME/threads_cli` (TTL 1h).
- Requests are rate-limited (default 1s apart), retried with backoff, and
  404/login-wall/429/5xx responses map to distinct exit codes (3/4/5/6).

## Honest limits

- **Anonymous window only:** you see roughly the most recent posts/replies that
  the logged-out page embeds — there is no pagination without credentials.
- **Conversation coverage is explicit:** `post --conversation` nests the replies
  Threads exposes and reports `meta.coverage` as `partial` when the post's
  source reply count is larger than the fetched set; it never claims a complete
  thread.
- **Reply context:** reply rows carry `reply_to_id` (the parent post/reply id),
  `reply_to_author_*`, `reply_level`, and `root_post_author_*`. For profile
  replies, `--context` fetches the parent post so agents can trace the
  conversation without guessing.
- **Public data only:** private accounts, login-walled content, and anything
  requiring authentication is unavailable (exit code 4).
- **Search** returns roughly one page of results; `--type` is forwarded as the
  `serp_type` query parameter, but Threads does not document `top`/`recent`
  values for the anonymous surface, so results may not differ.
- Threads rotates its embedded-data format periodically; parsers degrade
  gracefully and report "not found" rather than inventing data.

## Development

```sh
uv sync
uv run pytest -q -m 'not slow'   # unit tests
uv run pytest -q -m slow         # live endpoint tests (may be throttled)
uv run ruff check .
```

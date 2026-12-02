# threads-cli — Public Threads data from the command line

<div align="center">
  <img src="assets/threads_cli_illustration.webp" alt="threads-cli — anonymous CLI for public Threads data, built for humans and agents">
</div>

<div align="center">

![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-blue.svg)
![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![License](https://img.shields.io/badge/License-MIT-blue.svg)
![Release](https://img.shields.io/github/v/release/quangdang46/threads_cli?include_prereleases)

</div>

**Read public Threads profiles, posts, replies, and search results — no login, no API token, no browser.**  
`threads` parses the server-rendered HTML Threads serves to crawlers and emits clean tables, JSON, JSONL, CSV, or YAML. Built for shell users and AI agents that need structured social data on demand.

> **Warning:** automated access to Threads may violate Meta's Terms of Service.
> This tool is for personal, low-volume use. You are responsible for complying
> with the Terms of Service and applicable law. Use `--delay`, `--retries`,
> and the built-in cache to be polite.

<div align="center">

```bash
curl -fsSL "https://raw.githubusercontent.com/quangdang46/threads_cli/main/install.sh?$(date +%s)" \
  | bash -s -- --easy-mode --verify
```

Windows: `irm "https://raw.githubusercontent.com/quangdang46/threads_cli/main/install.ps1" | iex`

</div>

## Agent Quickstart

`threads` is agent-first: every data command supports `-o json` / `-o jsonl`,
errors are a parseable JSON envelope on stderr, and `capabilities` describes
the whole surface in one call. **Do not** scrape the TUI output — always pass
`-o json` (or rely on the auto JSONL-when-piped default).

```sh
threads capabilities                              # machine-readable surface map
threads profile zuck -o json                      # one JSON doc per entity
threads profile zuck --replies --context -n 5 -o jsonl   # streamable rows
threads reposts meta -n 10 -o json                       # repost history of @meta
threads post 'https://www.threads.com/@zuck/post/DgHQuRJm8lC' --conversation -o json
threads db build zuck --db zuck.db                # offline SQLite snapshot
threads db query 'SELECT username, text FROM posts LIMIT 5' --db zuck.db -o json
```

**I/O contract:**

| Stream | Content |
|---|---|
| stdout | Data only — table, JSON, JSONL, CSV, YAML, URL, or raw |
| stderr | Diagnostics, warnings, error envelopes |
| exit 0 | Success · non-zero | Failure (see codes below) |

Error envelope (with `-o json`/`jsonl`):

```json
{"ok": false, "error": {"code": "NOT_FOUND", "message": "...", "exit_code": 3}}
```

| Exit | Code | Meaning |
|---:|---|---|
| 1 | `UNKNOWN` | Unexpected failure |
| 2 | `USAGE` | Bad arguments |
| 3 | `NOT_FOUND` | Post/profile/search miss |
| 4 | `LOGIN_REQUIRED` | Login wall, private account |
| 5 | `RATE_LIMITED` | HTTP 429 |
| 6 | `NETWORK` | Timeout, DNS, 5xx after retries |

See [`AGENTS.md`](AGENTS.md) for the agent integration blurb.

## TL;DR

**The problem.** Getting public Threads data today means either applying for
the official API (app review, access tokens, rate budgets) or driving a real
browser through login walls and DOM churn. Both are heavy for "what did @zuck
post this week?"

**The solution.** `threads-cli` impersonates a crawler User-Agent, reads the
server-rendered HTML Threads already publishes to crawlers, and normalizes it
into typed records you can pipe anywhere. No credentials, no browser, ~1s
polite rate limit by default.

**Why threads-cli?**

| Capability | threads-cli | Threads API | Browser automation |
|---|:---:|:---:|:---:|
| No login / API token | ✅ | ❌ token required | ⚠️ often walled |
| Profiles, posts, replies, reposts, search | ✅ | ⚠️ limited endpoints | ✅ |
| Structured output (JSON/JSONL/CSV) | ✅ 8 formats | ✅ JSON | ❌ you build it |
| Reply context (`reply_to_*`, `--context`) | ✅ | ⚠️ | ❌ manual |
| Offline SQLite snapshots (`db`) | ✅ | ❌ | ❌ |
| Agent contract (exit codes, envelopes) | ✅ | ⚠️ | ❌ |
| Setup | one curl line | app + review | Playwright + selectors |
| Footprint | single Python CLI | SDK + token mgmt | browser + driver |

## Quick Example

```sh
threads profile zuck                        # profile record (table on TTY)
threads profile zuck --posts -n 5           # recent posts
threads profile zuck --replies -n 10        # replies by zuck across posts
threads profile zuck --replies --context -n 5 -o json   # + parent post context
threads profile zuck --reposts -n 10 -o jsonl           # repost history (alias: reposts zuck)
threads profile zuck --activity -n 10       # posts + replies, newest first
threads feed zuck -n 10 -o jsonl            # JSONL stream (auto when piped)
threads post 'https://www.threads.com/@zuck/post/DgHQuRJm8lC'
threads post '<permalink>' --conversation -o json      # nested reply tree
threads replies '<permalink>' -n 20          # flat reply list
threads search "ai" --type top -n 10         # public keyword search
threads oembed '<permalink>'                 # tokenless oEmbed metadata
threads id '<permalink>'                     # offline URL/handle classifier
threads db build zuck --db zuck.db           # snapshot to SQLite
threads db query 'SELECT username, text FROM posts LIMIT 5' --db zuck.db
threads whoami && threads config show        # access mode + resolved config
threads version
```

Global flags (before the subcommand): `-o/--output auto|table|json|jsonl|csv|tsv|yaml|url|raw`,
`--fields a,b,c`, `--no-header`, `--template '{{username}}: {{text}}'`,
`-n/--limit`, `--delay`, `--retries`, `--timeout`, `--no-cache`, `--cache-ttl`,
`--lang`, `--proxy`, `--user-agent`, `-q/--quiet`, `-v/--verbose`.

## Installation

| Method | Command |
|---|---|
| curl installer (macOS/Linux) | `curl -fsSL "https://raw.githubusercontent.com/quangdang46/threads_cli/main/install.sh?$(date +%s)" \| bash -s -- --easy-mode --verify` |
| PowerShell (Windows) | `irm "https://raw.githubusercontent.com/quangdang46/threads_cli/main/install.ps1" \| iex` |
| uv | `uv tool install threads-cli` |
| pipx | `pipx install threads-cli` |
| pip | `pip install threads-cli` |
| from source | `uv tool install git+https://github.com/quangdang46/threads_cli` |

The installer auto-detects `uv`/`pipx`/`pip`, verifies the release SHA-256,
and falls back to a git source build. Flags: `--method uv|pipx|pip`,
`--version vX.Y.Z`, `--easy-mode`, `--verify`, `--from-source`,
`--uninstall`, `--check`, `--dry-run`. From a checkout: `uv sync && uv run threads --help`.

## Commands

| Command | Description |
|---|---|
| `profile TARGET` | Profile, or feeds via `--posts`, `--replies`, `--activity`, `--replies --context` |
| `feed TARGET` | Alias for `profile TARGET --posts` |
| `post TARGET` | One post (`--replies`, `--conversation`, `--raw`) |
| `replies TARGET` | Flat reply list visible on a post page |
| `reposts TARGET` | Repost history: original post + `reposted_by`/`reposted_at` (also `profile --reposts`) |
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

## Design principles

| Principle | How it shows up |
|---|---|
| Anonymous-first | Crawler User-Agent + SSR HTML parsing; zero credentials |
| Polite by default | 1s `--delay`, 4 `--retries` with backoff, 1h disk cache |
| Honest coverage | `meta.coverage: partial` instead of fake-complete threads |
| Agent-native output | `-o json/jsonl`, structured error envelopes, `capabilities` |
| Offline-capable | `id` classifies without network; `db` snapshots for repeated queries |
| Graceful degradation | Parse failures report "not found", never invent data |

## How it works

- Requests use a crawler User-Agent (`Googlebot`), which makes Threads return
  server-rendered HTML containing `<script type="application/json">` blocks.
- Profiles, post feeds, post pages (including a window of replies), and the
  `/search` page are parsed from those blocks. `oembed` uses the official
  tokenless `graph.threads.com/v1.0/oembed` endpoint.
- Responses are cached on disk under `$XDG_CACHE_HOME/threads_cli` (TTL 1h).
- Requests are rate-limited (default 1s apart), retried with backoff, and
  404/login-wall/429/5xx responses map to distinct exit codes (3/4/5/6).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Exit 4 / `LOGIN_REQUIRED` | Private account or login wall | Only public data is available; try `oembed` for the post |
| Exit 5 / `RATE_LIMITED` | HTTP 429 from Threads | Raise `--delay`, lower `-n`, wait, check `threads cache dir` |
| Empty replies / `coverage: partial` | Anonymous window is limited | Expected — Threads only embeds a recent window logged-out |
| `search` results look identical for `--type` | Anonymous surface ignores `serp_type` | Known limit; Threads doesn't document the param publicly |
| Windows: `threads` not found after pip install | Scripts dir not on PATH | Re-run installer with `--easy-mode`, or open a new terminal |
| Stale results | 1h cache TTL | `threads cache clear` or `--no-cache` |

## Limitations

- **Anonymous window only:** you see roughly the most recent posts/replies
  that the logged-out page embeds — there is no pagination without credentials.
- **Conversation coverage is explicit:** `post --conversation` nests the
  replies Threads exposes and reports `meta.coverage` as `partial` when the
  fetched set is smaller than the source count; it never claims a complete
  thread.
- **Reply context:** reply rows carry `reply_to_id`, `reply_to_author_*`,
  `reply_level`, and `root_post_author_*`. For profile replies, `--context`
  fetches the parent post so agents can trace conversations without guessing.
- **Repost history:** `reposts TARGET` reads `/@handle/reposts` and returns
  each repost as the *original* post's fields (URL, author, text, media,
  engagement) plus `repost_id`, `reposted_by`, and `reposted_at`. Like other
  feeds it is limited to the anonymous window — there is no pagination.
- **Public data only:** private accounts, login-walled content, and anything
  requiring authentication is unavailable (exit code 4).
- **Search** returns roughly one page of results.
- Threads rotates its embedded-data format periodically; parsers degrade
  gracefully and report "not found" rather than inventing data.

## FAQ

**Do I need a Threads account or API token?**  
No. It reads the public SSR HTML with a crawler User-Agent. `oembed` uses a
tokenless endpoint.

**Is this allowed by Meta?**  
Automated access may violate Meta's Terms of Service. Use it for personal,
low-volume purposes and respect `--delay`/cache defaults. You are responsible
for compliance.

**Why not just use the official Threads API?**  
The API requires an app, access token, and review, and exposes fewer
endpoints anonymously. `threads-cli` trades completeness for zero-friction
public reads.

**Can it get *all* replies to a post?**  
No — only the window Threads embeds on the public page. `--conversation`
reports `meta.coverage` honestly instead of padding.

**Does it work offline?**  
`id` classifies identifiers without network, and `db query` runs fully
offline against a previously built snapshot.

**What Python do I need?**  
Python ≥ 3.11 for source installs; the installer prefers `uv`/`pipx` which
manage their own environments.

## Development

```sh
uv sync
uv run pytest -q -m 'not slow'   # unit tests
uv run pytest -q -m slow         # live endpoint tests (may be throttled)
uv run ruff check .
```

Releases are built by CI on `v*` tags (`uv build` → wheel + sdist + SHA-256).

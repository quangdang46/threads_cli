# AGENTS.md

Guidance for AI agents using `threads-cli` (`threads`).

## Non-negotiables

- **Always pass `-o json` or `-o jsonl`** (or rely on the auto JSONL-when-piped
  default). Never parse the table output — it is for humans.
- **stdout is data only.** Diagnostics and warnings go to stderr. Treat any
  stdout line as payload.
- **Check the exit code.** `0` = success; `2` usage, `3` not found, `4` login
  wall/private, `5` rate limited, `6` network. With `-o json`/`jsonl`, errors
  arrive as `{"ok": false, "error": {...}}` on stderr.
- **Respect `meta.coverage`.** `post --conversation` returns only the replies
  Threads exposes anonymously and reports `partial` when truncated. Do not
  present partial threads as complete.
- **Be polite.** Keep the default `--delay 1.0` and cache enabled. Lower
  `-n/--limit` instead of hammering. On exit 5, back off and retry later —
  do not loop.

## Useful commands

```sh
threads capabilities                                # machine-readable surface map
threads profile <handle> --replies --context -o jsonl
threads reposts <handle> -o jsonl                   # repost history (original post + reposted_by/at)
threads post <permalink> --conversation -o json
threads db build <handle> --db snap.db              # offline snapshot
threads db query 'SELECT ...' --db snap.db -o json  # fully offline
threads id <input>                                  # offline identifier classifier
```

`TARGET` accepts `handle`, `@handle`, profile URL, post permalink, shortcode,
or numeric pk. Run `threads <command> --help` for flags.

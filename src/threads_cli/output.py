"""Row projection and output formatting (table/json/jsonl/csv/tsv/yaml/url/raw)."""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections.abc import Iterable
from typing import Any

import yaml
from rich.console import Console
from rich.table import Table

FORMATS = ("auto", "table", "json", "jsonl", "csv", "tsv", "yaml", "url", "raw")

_TEMPLATE_RE = re.compile(r"\{\{\.?([A-Za-z0-9_]+)\}\}")


def resolve_format(fmt: str, stream=None) -> str:
    if fmt != "auto":
        return fmt
    stream = stream or sys.stdout
    return "table" if hasattr(stream, "isatty") and stream.isatty() else "jsonl"


def project(rows: list[dict], fields: list[str] | None) -> list[dict]:
    if not fields:
        return rows
    return [{f: r.get(f, "") for f in fields} for r in rows]


def parse_fields(spec: str | None) -> list[str] | None:
    if not spec:
        return None
    return [f.strip() for f in spec.split(",") if f.strip()]


def render_template(rows: list[dict], template: str) -> str:
    lines = []
    for r in rows:
        lines.append(_TEMPLATE_RE.sub(lambda m, row=r: str(row.get(m.group(1), "")), template))
    return "\n".join(lines)


def render(
    rows: Iterable[dict],
    fmt: str = "auto",
    fields: list[str] | None = None,
    no_header: bool = False,
    template: str | None = None,
    stream=None,
) -> str:
    rows = [r for r in rows if isinstance(r, dict)]
    fmt = resolve_format(fmt, stream)
    if template:
        return render_template(rows, template)
    if fmt == "raw":
        return "\n".join(str(r.get("raw", json.dumps(r, default=str))) for r in rows)
    if fmt == "url":
        return "\n".join(_pick_url(r) for r in rows if _pick_url(r))

    data = project(rows, fields)

    if fmt == "json":
        return json.dumps(data, indent=2, ensure_ascii=False, default=str)
    if fmt == "jsonl":
        return "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in data)
    if fmt == "yaml":
        return yaml.safe_dump(data, sort_keys=False, allow_unicode=True).rstrip()
    if fmt in ("csv", "tsv"):
        return _render_delimited(data, fmt, no_header)
    if fmt == "table":
        return _render_table(data, no_header)
    raise ValueError(f"unknown output format: {fmt}")


def _pick_url(r: dict) -> str:
    for k in ("permalink", "url", "profile_pic_url"):
        if r.get(k):
            return str(r[k])
    return ""


def _render_delimited(data: list[dict], fmt: str, no_header: bool) -> str:
    if not data:
        return ""
    delim = "\t" if fmt == "tsv" else ","
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf, fieldnames=list(data[0].keys()), delimiter=delim, lineterminator="\n"
    )
    if not no_header:
        writer.writeheader()
    for r in data:
        writer.writerow({k: "" if v is None else v for k, v in r.items()})
    return buf.getvalue().rstrip("\n")


def _render_table(data: list[dict], no_header: bool) -> str:
    if not data:
        return ""
    keys = list(data[0].keys())
    console = Console(file=io.StringIO(), force_terminal=False, width=200)
    table = Table(show_header=not no_header, header_style="bold", box=None)
    for k in keys:
        table.add_column(k, overflow="fold")
    for r in data:
        table.add_row(*["" if r.get(k) is None else str(r.get(k)) for k in keys])
    console.print(table)
    return console.file.getvalue().rstrip("\n")


def emit(rows: Iterable[dict] | dict, **kwargs: Any) -> str:
    """Normalize a single dict or iterable of dicts into rendered output."""
    if isinstance(rows, dict):
        rows = [rows]
    return render(list(rows), **kwargs)

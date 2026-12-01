import json

from threads_cli import output

ROWS = [
    {"id": "1", "username": "zuck", "text": "hi", "permalink": "https://x/1"},
    {"id": "2", "username": "jack", "text": "yo", "permalink": "https://x/2"},
]


def test_jsonl():
    out = output.render(ROWS, fmt="jsonl")
    lines = out.strip().split("\n")
    assert len(lines) == 2
    assert json.loads(lines[0])["username"] == "zuck"


def test_json():
    out = output.render(ROWS, fmt="json")
    data = json.loads(out)
    assert len(data) == 2
    assert data[1]["id"] == "2"


def test_csv_tsv():
    csv_out = output.render(ROWS, fmt="csv")
    assert csv_out.split("\n")[0] == "id,username,text,permalink"
    tsv_out = output.render(ROWS, fmt="tsv")
    assert "\t" in tsv_out.split("\n")[0]
    no_head = output.render(ROWS, fmt="csv", no_header=True)
    assert "id,username" not in no_head.split("\n")[0]


def test_yaml():
    out = output.render(ROWS, fmt="yaml")
    assert "username: zuck" in out


def test_table():
    out = output.render(ROWS, fmt="table")
    assert "zuck" in out and "jack" in out


def test_url_format():
    out = output.render(ROWS, fmt="url")
    assert out.split("\n") == ["https://x/1", "https://x/2"]


def test_fields_projection():
    out = output.render(ROWS, fmt="jsonl", fields=["id", "username"])
    row = json.loads(out.split("\n")[0])
    assert row == {"id": "1", "username": "zuck"}


def test_template():
    out = output.render(ROWS, fmt="auto", template="@{{username}}: {{.text}}")
    assert out.split("\n") == ["@zuck: hi", "@jack: yo"]


def test_auto_is_jsonl_when_piped():
    # io.StringIO has no isatty -> jsonl
    import io

    out = output.render(ROWS, fmt="auto", stream=io.StringIO())
    assert out.strip().startswith("{")

"""Live tests against the real threads.com endpoints.

Skipped in normal runs; enable with `pytest -m slow`.
"""

import pytest

from threads_cli.client import Client, Config, ThreadsError

POST_URL = "https://www.threads.com/@zuck/post/DgHQuRJm8lC"


def _client() -> Client:
    return Client(Config(delay=0.5, retries=2, timeout=30.0))


def _allow_skip(e: ThreadsError):
    # Skip on rate-limit / network / login-wall rather than fail hard: Threads
    # may throttle datacenter IPs or change its crawler surface.
    if e.exit_code in (4, 5, 6):
        pytest.skip(str(e))
    raise e


@pytest.mark.slow
def test_live_profile_posts():
    client = _client()
    try:
        posts = client.profile_posts("zuck")
    except ThreadsError as e:
        _allow_skip(e)
    assert posts, "expected at least one post"
    assert posts[0].username == "zuck"
    assert posts[0].permalink.startswith("https://www.threads.com/@zuck/post/")


@pytest.mark.slow
def test_live_post_replies():
    client = _client()
    try:
        post = client.post(POST_URL)
        replies = client.post_replies(POST_URL)
    except ThreadsError as e:
        _allow_skip(e)
    assert post.shortcode == "DgHQuRJm8lC"
    assert replies, "expected at least one reply"
    reply_ids = {r.id for r in replies}
    assert all(r.parent_id == post.id or r.parent_id in reply_ids for r in replies)
    assert all(r.root_id == post.id for r in replies)


@pytest.mark.slow
def test_live_search():
    client = _client()
    try:
        results = client.search("zuck")
    except ThreadsError as e:
        _allow_skip(e)
    assert results, "expected search hits"
    assert all(r.query == "zuck" for r in results)


@pytest.mark.slow
def test_live_oembed():
    client = _client()
    try:
        result = client.oembed(POST_URL)
    except ThreadsError as e:
        _allow_skip(e)
    assert result.type
    assert result.provider_name.lower().startswith("threads")
    assert "threads" in result.html.lower() or "blockquote" in result.html.lower()

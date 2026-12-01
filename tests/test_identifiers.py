from threads_cli.identifiers import (
    classify,
    pk_to_shortcode,
    shortcode_to_pk,
)


def test_bare_handle():
    i = classify("zuck")
    assert i.kind == "profile"
    assert i.handle == "zuck"
    assert i.url == "https://www.threads.com/@zuck"


def test_at_handle():
    i = classify("@zuck")
    assert i.kind == "profile"
    assert i.handle == "zuck"


def test_profile_url():
    i = classify("https://www.threads.com/@zuck")
    assert i.kind == "profile"
    assert i.handle == "zuck"


def test_threads_net_normalized():
    i = classify("https://www.threads.net/@zuck")
    assert i.kind == "profile"
    assert i.handle == "zuck"
    assert i.url.startswith("https://www.threads.com")


def test_post_url():
    i = classify("https://www.threads.com/@zuck/post/DgHQuRJm8lC")
    assert i.kind == "post"
    assert i.handle == "zuck"
    assert i.shortcode == "DgHQuRJm8lC"
    assert i.url == "https://www.threads.com/@zuck/post/DgHQuRJm8lC"


def test_post_url_no_at():
    i = classify("https://www.threads.com/zuck/post/AbCdEfGhIjK")
    assert i.kind == "post"
    assert i.handle == "zuck"


def test_numeric_pk_is_post():
    i = classify("4037269139215862082")
    assert i.kind == "post"
    assert i.pk == "4037269139215862082"


def test_bare_shortcode_is_post():
    # shortcodes may contain -/_ which handles cannot, making them unambiguous
    i = classify("AbCdEf_123-")
    assert i.kind == "post"
    assert i.shortcode == "AbCdEf_123-"


def test_unknown():
    assert classify("").kind == "unknown"
    assert classify("not a url at all!!!").kind == "unknown"


def test_shortcode_pk_roundtrip():
    pk = "4037269139215862082"
    code = pk_to_shortcode(pk)
    assert code
    assert shortcode_to_pk(code) == pk


def test_shortcode_to_pk_known():
    # DgHQuRJm8lC is the real shortcode for zuck's post pk 4037269139215862082
    assert shortcode_to_pk("DgHQuRJm8lC") == "4037269139215862082"

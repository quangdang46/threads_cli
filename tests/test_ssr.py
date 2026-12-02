import json

from threads_cli import ssr


def _block(obj) -> str:
    return '<script type="application/json">' + json.dumps(obj) + "</script>"


def _page(*blocks: str) -> str:
    return "<html><head></head><body>" + "".join(blocks) + "</body></html>"


def _user(**kw):
    u = {
        "pk": "63055343223",
        "username": "zuck",
        "full_name": "Mark Zuckerberg",
        "biography": "Mostly superintelligence and MMA takes",
        "profile_pic_url": "https://example.com/pic.jpg",
        "is_verified": True,
        "follower_count": 5789439,
        "following_count": 123,
        "text_post_app_is_private": False,
    }
    u.update(kw)
    return u


def _post(pk="111", code="AbCdEfGhIjK", user=None, **kw):
    p = {
        "pk": pk,
        "code": code,
        "media_type": 19,
        "taken_at": 1795500007,
        "like_count": 42,
        "caption": {"text": "hello threads"},
        "user": user or _user(),
        "text_post_app_info": {
            "direct_reply_count": 3,
            "repost_count": 1,
            "quote_count": 0,
            "is_reply": False,
            "reply_to_author": None,
            "share_info": {"quoted_post": None},
        },
    }
    p.update(kw)
    return p


# ── og meta ────────────────────────────────────────────────


def test_og_meta_both_attr_orders():
    page = (
        '<meta property="og:title" content="Mark Zuckerberg (@zuck) • Threads">'
        '<meta content="5.8M Followers" property="og:description">'
        '<meta property="og:image" content="https://x/img.jpg">'
    )
    og = ssr.og_meta(page)
    assert og["title"].startswith("Mark Zuckerberg")
    assert og["description"] == "5.8M Followers"
    assert og["image"] == "https://x/img.jpg"


# ── profile ────────────────────────────────────────────────


def test_parse_profile_ssr():
    payload = {"require": [["x", None, None, [{"data": {"user": _user()}}]]]}
    page = _page(
        _block(payload),
        '<meta property="og:title" content="Mark Zuckerberg (@zuck) • Threads, Say more">',
        '<meta property="og:description" content="5.8M Followers • 178 Threads • bio here">',
    )
    prof = ssr.parse_profile_ssr(page, "zuck")
    assert prof is not None
    assert prof.id == "63055343223"
    assert prof.username == "zuck"
    assert prof.name == "Mark Zuckerberg"
    assert prof.biography == "Mostly superintelligence and MMA takes"
    assert prof.follower_count == 5789439
    assert prof.following_count == 123
    assert prof.is_verified is True
    assert prof.url == "https://www.threads.com/@zuck"


def test_parse_profile_ssr_login_wall_returns_none():
    page = "<html><body>You must log in to continue</body></html>"
    assert ssr.parse_profile_ssr(page, "ghost") is None


def test_parse_profile_ssr_no_user_object_returns_none():
    page = _page('<meta property="og:title" content="No One (@ghost) • Threads">')
    assert ssr.parse_profile_ssr(page, "ghost") is None


# ── posts ──────────────────────────────────────────────────


def test_parse_posts_ssr_thread_items():
    post = _post()
    payload = {
        "require": [
            [
                "x",
                None,
                None,
                [
                    {
                        "__bbox": {
                            "result": {
                                "data": {
                                    "mediaData": {
                                        "edges": [
                                            {"node": {"thread_items": [{"post": post}]}}
                                        ]
                                    }
                                }
                            }
                        }
                    }
                ],
            ]
        ]
    }
    posts = ssr.parse_posts_ssr(_page(_block(payload)))
    assert len(posts) == 1
    p = posts[0]
    assert p.id == "111"
    assert p.shortcode == "AbCdEfGhIjK"
    assert p.text == "hello threads"
    assert p.username == "zuck"
    assert p.like_count == 42
    assert p.reply_count == 3
    assert p.permalink == "https://www.threads.com/@zuck/post/AbCdEfGhIjK"


def test_parse_post_media_types():
    img = _post(pk="1", media_type=1, image_versions2={"candidates": [
        {"url": "https://x/small.jpg", "width": 10, "height": 10},
        {"url": "https://x/big.jpg", "width": 100, "height": 100},
    ]})
    p = ssr.parse_post(img)
    assert p.media_type == "IMAGE"
    assert p.media_urls == ["https://x/big.jpg"]
    assert p.has_media

    vid = _post(pk="2", media_type=2, video_versions=[{"url": "https://x/v.mp4", "width": 1, "height": 1}])
    p = ssr.parse_post(vid)
    assert p.media_type == "VIDEO"
    assert p.media_urls == ["https://x/v.mp4"]

    car = _post(pk="3", media_type=8, carousel_media=[
        {"image_versions2": {"candidates": [{"url": "https://x/a.jpg"}]}},
        {"video_versions": [{"url": "https://x/b.mp4"}]},
    ])
    p = ssr.parse_post(car)
    assert p.media_type == "CAROUSEL_ALBUM"
    assert p.media_urls == ["https://x/a.jpg", "https://x/b.mp4"]

    txt = _post(pk="4", media_type=19)
    p = ssr.parse_post(txt)
    assert p.media_type == "TEXT_POST"
    assert not p.has_media


def test_parse_post_reply_and_quote_flags():
    reply = _post(
        pk="9",
        text_post_app_info={
            "is_reply": True,
            "reply_to_post_id": "222",
            "reply_level": 2,
            "reply_to_author": {"pk": "111", "username": "zuck"},
            "root_post_author": {"pk": "333", "username": "root"},
            "share_info": {"quoted_post": {"pk": "555"}},
        },
    )
    p = ssr.parse_post(reply)
    assert p.is_reply
    assert p.reply_to_id == "222"
    assert p.reply_to_author_id == "111"
    assert p.reply_to_username == "zuck"
    assert p.reply_level == 2
    assert p.root_post_author_id == "333"
    assert p.root_post_author_username == "root"
    assert p.is_quote_post
    assert p.quoted_post_id == "555"


def test_parse_post_fragment_text_fallback():
    raw = _post(
        pk="7",
        caption=None,
        text_post_app_info={
            "text_fragments": {
                "fragments": [
                    {"fragment_type": "plaintext", "plaintext": "see "},
                    {
                        "fragment_type": "link",
                        "plaintext": "example.com",
                        "link_fragment": {"uri": "https://example.com", "display_text": "x"},
                    },
                ]
            }
        },
    )
    raw["caption"] = None
    p = ssr.parse_post(raw)
    assert p.text == "see example.com"
    assert p.links == [{"text": "x", "url": "https://example.com"}]


# ── post page ──────────────────────────────────────────────


def test_parse_post_page_main_and_replies():
    main = _post(pk="100", code="MainPost123")
    reply = _post(pk="200", code="ReplyPost12", text="a reply")
    reply["text_post_app_info"]["is_reply"] = True
    reply["text_post_app_info"]["reply_to_post_id"] = "100"
    reply["text_post_app_info"]["reply_to_author"] = {"pk": "100", "username": "zuck"}
    payload = {
        "require": [
            [
                "x",
                None,
                None,
                [
                    {
                        "__bbox": {
                            "result": {
                                "data": {
                                    "media": main,
                                    "media2": {
                                        "text_post_app_info": {
                                            "direct_replies": {
                                                "edges": [
                                                    {"node": {"posts": {"edges": [{"node": reply}]}}}
                                                ],
                                                "page_info": {"has_next_page": True},
                                            }
                                        }
                                    },
                                }
                            }
                        }
                    }
                ],
            ]
        ]
    }
    m, replies = ssr.parse_post_page(_page(_block(payload)))
    assert m is not None and m.id == "100"
    assert len(replies) == 1
    assert replies[0].id == "200"


def test_parse_post_page_generic_fallback():
    main = _post(pk="300", code="MainPost999")
    payload = {"data": {"items": [main, _post(pk="301", code="OtherPost1")]}}
    m, _replies = ssr.parse_post_page(_page(_block(payload)))
    assert m is not None and m.id == "300"


# ── reposts ────────────────────────────────────────────────


def _repost_wrapper(pk="900", code="WrapCode123", reposter="meta", original=None, **kw):
    wrapper = _post(
        pk=pk,
        code=code,
        user=_user(username=reposter, pk="999"),
        caption=None,
        media_type=18,
        taken_at=1795500100,
        text_post_app_info={
            "share_info": {"reposted_post": original if original is not None else _post(pk="800", code="OrigCode123")},
        },
    )
    wrapper.update(kw)
    return wrapper


def test_parse_reposts_ssr():
    original = _post(
        pk="800",
        code="OrigCode123",
        user=_user(username="zuck", pk="63055343223"),
        caption={"text": "original post"},
        like_count=1094,
    )
    wrapper = _repost_wrapper(original=original)
    payload = {"data": {"mediaData": {"edges": [{"node": {"thread_items": [{"post": wrapper}]}}]}}}
    reposts = ssr.parse_reposts_ssr(_page(_block(payload)))
    assert len(reposts) == 1
    r = reposts[0]
    assert r.repost_id == "900"
    assert r.repost_shortcode == "WrapCode123"
    assert r.reposter_username == "meta"
    assert r.reposted_at is not None
    assert r.post.id == "800"
    assert r.post.username == "zuck"
    assert r.post.text == "original post"
    assert r.post.like_count == 1094
    assert r.post.permalink == "https://www.threads.com/@zuck/post/OrigCode123"

    d = r.to_dict()
    assert d["reposted_by"] == "meta"
    assert d["username"] == "zuck"
    assert d["id"] == "800"


def test_parse_reposts_ssr_skips_non_reposts_and_dedupes():
    plain = _post(pk="1", code="PlainPost1")
    wrapper = _repost_wrapper()
    payload = {
        "data": {
            "mediaData": {
                "edges": [
                    {"node": {"thread_items": [{"post": plain}, {"post": wrapper}, {"post": wrapper}]}},
                    {"node": {"thread_items": [{"post": wrapper}]}},
                ]
            }
        }
    }
    reposts = ssr.parse_reposts_ssr(_page(_block(payload)))
    assert len(reposts) == 1


def test_parse_reposts_ssr_empty():
    assert ssr.parse_reposts_ssr(_page(_block({"data": {"items": []}}))) == []


# ── search ─────────────────────────────────────────────────


def test_parse_search_page():
    posts = [_post(pk=str(i), code=f"Code{i:08d}") for i in range(3)]
    payload = {"data": {"mediaData": {"edges": [{"node": {"thread_items": [{"post": p} for p in posts]}}]}}}
    results = ssr.parse_search_page(_page(_block(payload)), "zuck", "top")
    assert len(results) == 3
    assert results[0].query == "zuck"
    assert results[0].search_type == "top"
    assert results[0].username == "zuck"

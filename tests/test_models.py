from threads_cli.models import Post, build_conversation, reply_from_post


def test_build_conversation_nests_replies_and_reports_coverage():
    main = Post(id="100", shortcode="Main", text="root", username="alice", reply_count=3)
    child = Post(
        id="200",
        shortcode="Child",
        text="comment",
        username="bob",
        is_reply=True,
        reply_to_id="100",
        reply_to_author_id="u-alice",
        reply_to_username="alice",
        reply_level=1,
        root_post_author_id="u-alice",
        root_post_author_username="alice",
    )
    grandchild = Post(
        id="201",
        shortcode="Grand",
        text="nested reply",
        username="carol",
        is_reply=True,
        reply_to_id="200",
        reply_to_author_id="u-bob",
        reply_to_username="bob",
        reply_level=2,
        root_post_author_id="u-alice",
        root_post_author_username="alice",
    )

    replies = [
        reply_from_post(child, "100", "100"),
        reply_from_post(grandchild, "200", "100"),
    ]
    conv = build_conversation(main, replies)

    assert conv["type"] == "conversation"
    assert conv["post"]["id"] == "100"
    assert conv["meta"]["root_id"] == "100"
    assert conv["meta"]["fetched_replies"] == 2
    assert conv["meta"]["source_reply_count"] == 3
    assert conv["meta"]["coverage"] == "partial"
    assert conv["meta"]["max_depth"] == 2

    top = conv["replies"]
    assert len(top) == 1
    assert top[0]["id"] == "200"
    assert top[0]["parent_id"] == "100"
    assert top[0]["depth"] == 1
    assert len(top[0]["replies"]) == 1
    assert top[0]["replies"][0]["id"] == "201"
    assert top[0]["replies"][0]["parent_id"] == "200"
    assert top[0]["replies"][0]["root_id"] == "100"
    assert top[0]["replies"][0]["depth"] == 2


def test_build_conversation_marks_orphans_without_dropping_parent_id():
    main = Post(id="100", text="root", username="alice")
    reply = Post(
        id="300",
        text="orphan",
        username="dave",
        is_reply=True,
        reply_to_id="missing-parent",
        reply_level=3,
    )

    conv = build_conversation(main, [reply_from_post(reply, "missing-parent", "100")])

    assert len(conv["replies"]) == 1
    node = conv["replies"][0]
    assert node["id"] == "300"
    assert node["parent_id"] == "missing-parent"
    assert node["orphaned_parent_id"] == "missing-parent"
    assert node["depth"] == 1

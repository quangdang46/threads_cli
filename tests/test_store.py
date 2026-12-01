from threads_cli import store


def test_build_and_query(tmp_path):
    db = tmp_path / "t.db"
    conn = store.connect(db)
    store.upsert(
        conn,
        "profiles",
        store.PROFILE_COLS,
        {"id": "1", "username": "zuck", "follower_count": 5, "is_verified": True},
    )
    store.insert_many(
        conn,
        "posts",
        store.POST_COLS,
        [
            {"id": "p1", "text": "hello", "like_count": 3, "is_reply": False},
            {"id": "p2", "text": "reply", "like_count": 1, "is_reply": True},
        ],
    )
    conn.close()

    cols, rows = store.query(db, "SELECT username, follower_count FROM profiles")
    assert cols == ["username", "follower_count"]
    assert rows == [("zuck", 5)]

    cols, rows = store.query(db, "SELECT id, text FROM posts WHERE is_reply = 1")
    assert rows == [("p2", "reply")]

    cols, rows = store.query(db, "SELECT COUNT(*) AS n FROM posts")
    assert rows == [(2,)]

import pytest

from board.core.errors import Forbidden, Invalid, NotFound
from board.core.repository import Repository
from board.core.service import BoardService


LINKS = {
    "github_url": "https://github.com/owner/repo",
    "demo_url": "https://youtu.be/demo",
    "deploy_url": "https://example.com",
}


def mk(s, title="t", description="b", **links):
    return s.create_post(title=title, description=description, **{**LINKS, **links})


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "board.db")


@pytest.fixture
def svc(repo):
    return BoardService(repo, "alice")


@pytest.fixture
def other(repo):
    return BoardService(repo, "bob")


# --- 정상 CRUD ---


def test_create_and_get_post(svc):
    post = mk(svc, "  제목  ", "  본문  ")
    assert post.title == "제목"
    assert post.description == "본문"
    assert post.author == "alice"
    assert post.updated_at is None
    assert post.created_at.endswith("+00:00")

    detail = svc.get_post(post.id)
    assert detail.title == "제목"
    assert detail.comments == []
    assert detail.comment_count == 0


def test_update_post_partial(svc):
    post = mk(svc, "원래 제목", "원래 본문")
    updated = svc.update_post(post.id, title="새 제목")
    assert updated.title == "새 제목"
    assert updated.description == "원래 본문"
    assert updated.updated_at is not None

    updated = svc.update_post(post.id, description="새 본문")
    assert updated.title == "새 제목"
    assert updated.description == "새 본문"


def test_update_post_requires_field(svc):
    post = mk(svc, "t", "b")
    with pytest.raises(Invalid):
        svc.update_post(post.id)


def test_delete_post(svc):
    post = mk(svc, "t", "b")
    assert svc.delete_post(post.id).id == post.id
    with pytest.raises(NotFound):
        svc.get_post(post.id)


def test_comments_crud_and_order(svc, other):
    post = mk(svc, "t", "b")
    c1 = svc.add_comment(post.id, "첫 댓글")
    c2 = other.add_comment(post.id, "둘째 댓글")
    assert c1.author == "alice" and c2.author == "bob"

    detail = svc.get_post(post.id)
    assert [c.id for c in detail.comments] == [c1.id, c2.id]
    assert detail.comment_count == 2

    assert svc.delete_comment(c1.id).id == c1.id
    detail = svc.get_post(post.id)
    assert [c.id for c in detail.comments] == [c2.id]
    assert detail.comment_count == 1
    assert svc.list_posts().items[0].comment_count == 1


def test_get_post_limits_comments_to_100(svc):
    post = mk(svc, "t", "b")
    for i in range(105):
        svc.add_comment(post.id, f"c{i}")
    detail = svc.get_post(post.id)
    assert len(detail.comments) == 100
    assert detail.comment_count == 105
    assert detail.comments[0].body == "c0"


# --- 길이 경계값 ---


@pytest.mark.parametrize(
    ("title", "ok"),
    [("", False), ("   ", False), ("a", True), ("가" * 100, True), ("가" * 101, False),
     ("  " + "a" * 100 + "  ", True)],
)
def test_title_length(svc, title, ok):
    if ok:
        mk(svc, title, "b")
    else:
        with pytest.raises(Invalid):
            mk(svc, title, "b")


@pytest.mark.parametrize(("n", "ok"), [(0, False), (1, True), (10000, True), (10001, False)])
def test_description_length(svc, n, ok):
    if ok:
        mk(svc, "t", "x" * n)
    else:
        with pytest.raises(Invalid):
            mk(svc, "t", "x" * n)


@pytest.mark.parametrize(("n", "ok"), [(0, False), (1, True), (1000, True), (1001, False)])
def test_comment_length(svc, n, ok):
    post = mk(svc, "t", "b")
    if ok:
        svc.add_comment(post.id, "x" * n)
    else:
        with pytest.raises(Invalid):
            svc.add_comment(post.id, "x" * n)


def test_update_empty_string_is_invalid(svc):
    post = mk(svc, "t", "b")
    with pytest.raises(Invalid):
        svc.update_post(post.id, title="")


@pytest.mark.parametrize(("user", "ok"), [("a" * 20, True), ("a" * 21, False), ("  ", False)])
def test_author_length(repo, user, ok):
    s = BoardService(repo, user)
    if ok:
        assert mk(s, "t", "b").author == user
    else:
        with pytest.raises(Forbidden):
            mk(s, "t", "b")


def test_no_user_can_read_but_not_write(repo, svc):
    post = mk(svc, "t", "b")
    anon = BoardService(repo, None)
    assert anon.list_posts().total == 1
    assert anon.get_post(post.id).id == post.id
    with pytest.raises(Forbidden) as e:
        mk(anon, "t", "b")
    assert e.value.reason == "no_user"
    for call in (
        lambda: anon.update_post(post.id, title="x"),
        lambda: anon.delete_post(post.id),
        lambda: anon.add_comment(post.id, "x"),
    ):
        with pytest.raises(Forbidden):
            call()


# --- 없는 글 ---


def test_missing_post(svc):
    with pytest.raises(NotFound) as e:
        svc.get_post(999)
    assert e.value.kind == "post" and e.value.id == 999
    with pytest.raises(NotFound):
        svc.update_post(999, title="x")
    with pytest.raises(NotFound):
        svc.delete_post(999)
    with pytest.raises(NotFound):
        svc.add_comment(999, "x")
    with pytest.raises(NotFound):
        svc.delete_comment(999)


# --- 남의 글 ---


def test_cannot_update_or_delete_others_post(svc, other):
    post = mk(svc, "t", "b")
    with pytest.raises(Forbidden) as e:
        other.update_post(post.id, title="해킹")
    assert e.value.reason == "not_owner" and e.value.owner == "alice"
    with pytest.raises(Forbidden):
        other.delete_post(post.id)
    assert svc.get_post(post.id).title == "t"


def test_cannot_delete_others_comment(svc, other):
    post = mk(svc, "t", "b")
    c = svc.add_comment(post.id, "내 댓글")
    with pytest.raises(Forbidden):
        other.delete_comment(c.id)
    # 글 작성자도 남의 댓글은 못 지운다
    c2 = other.add_comment(post.id, "bob 댓글")
    with pytest.raises(Forbidden):
        svc.delete_comment(c2.id)


# --- 삭제된 글 ---


def test_deleted_post_hidden_everywhere(svc):
    post = mk(svc, "삭제될 글", "b")
    c = svc.add_comment(post.id, "댓글")
    svc.delete_post(post.id)

    assert svc.list_posts().total == 0
    assert svc.list_posts(query="삭제될").total == 0
    with pytest.raises(NotFound):
        svc.get_post(post.id)
    with pytest.raises(NotFound):
        svc.update_post(post.id, title="x")
    with pytest.raises(NotFound):
        svc.delete_post(post.id)
    with pytest.raises(NotFound):
        svc.add_comment(post.id, "x")
    with pytest.raises(NotFound):
        svc.delete_comment(c.id)


def test_deleted_comment_cannot_be_deleted_again(svc):
    post = mk(svc, "t", "b")
    c = svc.add_comment(post.id, "x")
    svc.delete_comment(c.id)
    with pytest.raises(NotFound):
        svc.delete_comment(c.id)


# --- 검색 ---


def test_two_char_korean_search(svc):
    hit = mk(svc, "공지", "내용")
    hit_body = mk(svc, "안내", "이번 주 공지사항입니다")
    mk(svc, "잡담", "아무 내용")
    result = svc.list_posts(query="공지")
    assert {p.id for p in result.items} == {hit.id, hit_body.id}
    assert result.total == 2


def test_search_escapes_wildcards(svc):
    pct = mk(svc, "할인 100%", "b")
    mk(svc, "1000원", "b")
    mk(svc, "100점", "b")
    result = svc.list_posts(query="100%")
    assert [p.id for p in result.items] == [pct.id]

    under = mk(svc, "a_b", "b")
    mk(svc, "axb", "b")
    assert [p.id for p in svc.list_posts(query="a_b").items] == [under.id]

    back = mk(svc, r"C:\path", "b")
    mk(svc, "C:path", "b")
    assert [p.id for p in svc.list_posts(query="\\").items] == [back.id]


def test_blank_query_lists_all(svc):
    mk(svc, "a", "b")
    mk(svc, "c", "d")
    assert svc.list_posts(query="   ").total == 2


def test_list_excludes_body(svc):
    mk(svc, "t", "비밀 본문")
    item = svc.list_posts().items[0]
    assert not hasattr(item, "description")
    assert not hasattr(item, "github_url")


# --- 페이지 ---


def test_pagination_boundaries(svc):
    ids = [mk(svc, f"글{i}", "b").id for i in range(45)]
    newest_first = list(reversed(ids))

    p1 = svc.list_posts(page=1, size=20)
    assert [p.id for p in p1.items] == newest_first[:20]
    assert (p1.page, p1.size, p1.total) == (1, 20, 45)

    p3 = svc.list_posts(page=3, size=20)
    assert [p.id for p in p3.items] == newest_first[40:]

    assert svc.list_posts(page=4, size=20).items == []
    assert svc.list_posts(page=4, size=20).total == 45

    assert len(svc.list_posts(size=50).items) == 45
    assert len(svc.list_posts(size=1).items) == 1


@pytest.mark.parametrize(("page", "size"), [(0, 20), (-1, 20), (1, 0), (1, 51)])
def test_pagination_invalid(svc, page, size):
    with pytest.raises(Invalid):
        svc.list_posts(page=page, size=size)


# --- 환경변수 ---


def test_from_env(tmp_path):
    db = tmp_path / "nested" / "dir" / "b.db"
    s = BoardService.from_env({"BOARD_DB": str(db), "BOARD_USER": "carol"})
    assert db.exists()
    assert mk(s, "t", "b").author == "carol"


# --- 서비스 소개 필수 항목 ---


def test_create_post_stores_all_fields(svc):
    post = mk(
        svc,
        "내 서비스",
        "  설명  ",
        github_url=" https://github.com/me/app ",
        demo_url="https://www.youtube.com/watch?v=abc",
        deploy_url="https://app.example.com",
    )
    assert post.description == "설명"
    assert post.github_url == "https://github.com/me/app"
    assert post.demo_url == "https://www.youtube.com/watch?v=abc"
    assert post.deploy_url == "https://app.example.com"
    assert post.author == "alice"
    assert svc.get_post(post.id).github_url == "https://github.com/me/app"


@pytest.mark.parametrize(
    ("field", "value", "ok"),
    [
        ("github_url", "https://github.com/a/b", True),
        ("github_url", "https://www.GitHub.com/a/b", True),
        ("github_url", "http://github.com/a/b", True),
        ("github_url", "https://gitlab.com/a/b", False),
        ("github_url", "https://github.com.evil.io/a", False),
        ("github_url", "github.com/a/b", False),
        ("demo_url", "https://youtu.be/x", True),
        ("demo_url", "ftp://files.example.com/demo.mp4", False),
        ("demo_url", "", False),
        ("demo_url", "   ", False),
        ("deploy_url", "https://localhost:3000", True),
        ("deploy_url", "javascript:alert(1)", False),
        ("deploy_url", "https://", False),
        ("deploy_url", "https://e.com/" + "a" * 486, True),
        ("deploy_url", "https://e.com/" + "a" * 487, False),
    ],
)
def test_link_validation(svc, field, value, ok):
    if ok:
        mk(svc, **{field: value})
    else:
        with pytest.raises(Invalid) as e:
            mk(svc, **{field: value})
        assert e.value.field == field


def test_update_links_partial(svc):
    post = mk(svc)
    updated = svc.update_post(post.id, demo_url="https://youtu.be/new")
    assert updated.demo_url == "https://youtu.be/new"
    assert updated.github_url == LINKS["github_url"]
    assert updated.deploy_url == LINKS["deploy_url"]
    with pytest.raises(Invalid):
        svc.update_post(post.id, github_url="https://bitbucket.org/a/b")


def test_search_matches_description_not_links(svc):
    hit = mk(svc, "앱", "공지 기능이 있는 서비스")
    mk(svc, "다른 앱", "b", deploy_url="https://공지.example.com")
    assert [p.id for p in svc.list_posts(query="공지").items] == [hit.id]


def test_migrates_old_schema(tmp_path):
    import sqlite3

    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        CREATE TABLE posts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            body TEXT NOT NULL, author TEXT NOT NULL, created_at TEXT NOT NULL,
            updated_at TEXT, deleted_at TEXT);
        CREATE TABLE comments (id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL REFERENCES posts(id), body TEXT NOT NULL,
            author TEXT NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT);
        INSERT INTO posts (title, body, author, created_at)
            VALUES ('옛 글', '옛 본문', 'alice', '2026-12-22T00:00:00.000000+00:00');
        """
    )
    conn.commit()
    conn.close()

    svc = BoardService(Repository(db), "alice")
    old = svc.get_post(1)
    assert old.description == "옛 본문"
    assert old.github_url == ""
    assert mk(svc).id == 2
    # 다시 열어도 문제 없다
    assert BoardService(Repository(db), "alice").list_posts().total == 2

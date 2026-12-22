import http.client
import threading
from urllib.parse import urlencode

import pytest

from board.core.service import BoardService
from board.web import BoardServer

LINKS = {
    "github": "https://github.com/owner/repo",
    "demo": "https://youtu.be/demo",
    "deploy": "https://example.com",
}


class Web:
    def __init__(self, server: BoardServer) -> None:
        self.server = server
        self.port = server.port

    def request(self, method: str, path: str, form: dict | None = None, host: str | None = None, csrf: bool = True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        body = None
        if form is not None:
            data = dict(form)
            if csrf:
                data.setdefault("csrf", self.server.csrf)
            body = urlencode(data)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request(method, path, body=body, headers=headers)
        r = conn.getresponse()
        text = r.read().decode("utf-8")
        conn.close()
        return r.status, r.getheader("Location"), text, r

    def get(self, path, **kw):
        status, _, text, _ = self.request("GET", path, **kw)
        return status, text

    def post(self, path, form, **kw):
        status, location, text, _ = self.request("POST", path, form, **kw)
        return status, location, text


@pytest.fixture
def env(tmp_path):
    return {"BOARD_DB": str(tmp_path / "board.db"), "BOARD_USER": "alice"}


@pytest.fixture
def web(env):
    server = BoardServer(0, env)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield Web(server)
    server.shutdown()
    server.server_close()


def seed(env, user="alice", title="할 일 앱", description="마감일 알림"):
    svc = BoardService.from_env({**env, "BOARD_USER": user})
    return svc.create_post(
        title=title,
        description=description,
        github_url=LINKS["github"],
        demo_url=LINKS["demo"],
        deploy_url=LINKS["deploy"],
    )


def test_list_empty_and_with_posts(web, env):
    status, html = web.get("/")
    assert status == 200
    assert "아직 소개된 서비스가 없습니다" in html
    assert "작성자 <strong>alice</strong>" in html
    seed(env, title="공지 서비스")
    seed(env, title="다른 앱")
    status, html = web.get("/")
    assert html.index("다른 앱") < html.index("공지 서비스")
    status, html = web.get("/?" + urlencode({"q": "공지"}))
    assert "공지 서비스" in html and "다른 앱" not in html
    assert "검색 결과 1개" in html


def test_create_flow(web):
    status, html = web.get("/posts/new")
    assert status == 200 and 'name="csrf"' in html
    form = {"title": "할 일 관리 앱", "description": "마감일 알림", **LINKS}
    status, location, _ = web.post("/posts", form)
    assert status == 303 and location == "/posts/1?saved=1"
    status, html = web.get(location)
    assert status == 200
    assert "저장했습니다." in html
    assert "할 일 관리 앱" in html
    assert 'href="https://github.com/owner/repo"' in html
    assert 'rel="noopener noreferrer nofollow"' in html


def test_create_invalid_keeps_values(web):
    form = {"title": "내 앱", "description": "설명", **LINKS, "github": "https://gitlab.com/a/b"}
    status, _, html = web.post("/posts", form)
    assert status == 400
    assert "github.com 주소여야 합니다" in html
    assert 'value="내 앱"' in html


def test_edit_comment_delete_flow(web, env):
    post = seed(env)
    status, html = web.get(f"/posts/{post.id}/edit")
    assert status == 200 and 'value="할 일 앱"' in html
    form = {"title": "할 일 앱 2", "description": "새 설명", **LINKS, "deploy": "https://todo2.example.com"}
    status, location, _ = web.post(f"/posts/{post.id}/edit", form)
    assert status == 303
    _, html = web.get(f"/posts/{post.id}")
    assert "할 일 앱 2" in html and "https://todo2.example.com" in html and "수정 " in html

    status, location, _ = web.post(f"/posts/{post.id}/comments", {"body": "멋지네요"})
    assert status == 303 and location == f"/posts/{post.id}"
    _, html = web.get(f"/posts/{post.id}")
    assert "댓글 1개" in html and "멋지네요" in html

    status, location, _ = web.post("/comments/1/delete", {"post_id": str(post.id)})
    assert status == 303 and location == f"/posts/{post.id}"
    _, html = web.get(f"/posts/{post.id}")
    assert "댓글 0개" in html

    status, html = web.get(f"/posts/{post.id}/delete")
    assert status == 200 and "글을 삭제할까요?" in html
    status, location, _ = web.post(f"/posts/{post.id}/delete", {})
    assert status == 303 and location == "/"
    status, html = web.get(f"/posts/{post.id}")
    assert status == 404 and "1번 글이 없습니다." in html


def test_html_is_escaped(web, env):
    post = seed(env, title="<script>alert(1)</script>", description='"><img src=x onerror=alert(1)>')
    web.post(f"/posts/{post.id}/comments", {"body": "<b>굵게</b>"})
    _, html = web.get(f"/posts/{post.id}")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img src=x" not in html
    assert "<b>굵게</b>" not in html and "&lt;b&gt;굵게&lt;/b&gt;" in html
    _, html = web.get("/")
    assert "<script>alert(1)</script>" not in html


def test_security_headers(web):
    _, _, _, r = web.request("GET", "/")
    assert "default-src 'none'" in r.getheader("Content-Security-Policy")
    assert r.getheader("X-Content-Type-Options") == "nosniff"


def test_post_without_csrf_is_rejected(web, env):
    form = {"title": "t", "description": "d", **LINKS}
    status, _, html = web.post("/posts", form, csrf=False)
    assert status == 403 and "요청 거부" in html
    status, _, _ = web.post("/posts", {**form, "csrf": "wrong"}, csrf=False)
    assert status == 403
    assert BoardService.from_env(env).list_posts().total == 0


def test_foreign_host_is_rejected(web):
    status, _ = web.get("/", host="evil.example.com")
    assert status == 400
    status, _, _ = web.post("/posts", {"title": "t"}, host=f"evil.example.com:{web.port}")
    assert status == 400


def test_others_post_is_read_only(web, env):
    post = seed(env, user="mallory", title="남의 글")
    _, html = web.get(f"/posts/{post.id}")
    assert f'/posts/{post.id}/edit' not in html
    status, html = web.get(f"/posts/{post.id}/edit")
    assert status == 403 and "mallory님의 글이라 수정할 수 없습니다" in html
    status, _, html = web.post(f"/posts/{post.id}/delete", {})
    assert status == 403 and "본인 글만 수정·삭제할 수 있습니다" in html
    assert BoardService.from_env(env).get_post(post.id).title == "남의 글"


def test_read_only_without_user(env):
    server = BoardServer(0, {"BOARD_DB": env["BOARD_DB"]})
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        w = Web(server)
        post = seed(env)
        _, html = w.get("/")
        assert "읽기 전용" in html and "/posts/new" not in html
        _, html = w.get(f"/posts/{post.id}")
        assert "BOARD_USER를 지정하면 댓글을 쓸 수 있습니다" in html
        status, html = w.get("/posts/new")
        assert status == 403 and "BOARD_USER" in html
        status, _, _ = w.post(f"/posts/{post.id}/comments", {"body": "hi"})
        assert status == 403
    finally:
        server.shutdown()
        server.server_close()


def test_unknown_path_and_bad_page(web):
    status, _ = web.get("/nope")
    assert status == 404
    status, _ = web.get("/?page=abc")
    assert status == 200

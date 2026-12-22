"""로컬 웹 화면 어댑터: URL 처리, HTML 출력, core 오류 변환만 담당한다.

- 표준 라이브러리 http.server만 쓴다(새 의존성 없음).
- 127.0.0.1에만 묶는다. 로그인이 없으므로 다른 기기에서 접속하게 열면 안 된다.
- 글과 댓글은 신뢰할 수 없는 데이터라 출력할 때 모두 HTML 이스케이프한다.
- 다른 사이트가 이 서버로 폼을 보내지 못하게 쓰기 요청마다 CSRF 토큰과 Host를 검사한다.
"""

import hmac
import re
import secrets
import sys
from collections.abc import Mapping
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from board.core.errors import BoardError, Forbidden, Invalid, NotFound
from board.core.models import Post, PostDetail, PostList
from board.core.service import (
    AUTHOR_MAX,
    COMMENT_BODY_MAX,
    DESCRIPTION_MAX,
    TITLE_MAX,
    URL_MAX,
    BoardService,
)

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY = 256 * 1024
PAGE_SIZE = 20

FIELDS = [
    # (폼 이름, 서비스 인자, 라벨, 최대 길이, 예시)
    ("title", "title", "서비스 이름", TITLE_MAX, "할 일 관리 앱"),
    ("github", "github_url", "GitHub 링크", URL_MAX, "https://github.com/소유자/저장소"),
    ("demo", "demo_url", "데모 영상", URL_MAX, "https://youtu.be/..."),
    ("deploy", "deploy_url", "배포 링크", URL_MAX, "https://example.com"),
]


def next_action(e: BoardError) -> str:
    if isinstance(e, NotFound):
        return "목록에서 번호를 다시 확인하세요." if e.kind == "post" else "글을 새로 고쳐 댓글을 다시 확인하세요."
    if isinstance(e, Forbidden):
        if e.reason in ("no_user", "invalid_user"):
            return f"BOARD_USER 환경변수에 작성자 이름(1~{AUTHOR_MAX}자)을 지정하고 board web을 다시 실행하세요."
        if e.kind == "post":
            return "본인 글만 수정·삭제할 수 있습니다. 의견은 댓글로 남기세요."
        return "본인 댓글만 삭제할 수 있습니다."
    if isinstance(e, Invalid):
        return {
            "github_url": "https://github.com/소유자/저장소 형식으로 입력하세요.",
            "demo_url": "데모 영상 주소(예: YouTube 링크)를 http/https로 입력하세요.",
            "deploy_url": "서비스가 배포된 주소를 http/https로 입력하세요.",
            "update_fields": "바꿀 항목을 하나 이상 입력하세요.",
        }.get(e.field, "길이를 맞춰 다시 입력하세요.")
    return "입력을 확인하고 다시 시도하세요."


# --- HTML ---

CSS = """
:root { --bg:#fff; --fg:#1f2328; --muted:#59636e; --line:#d1d9e0; --soft:#f6f8fa;
  --accent:#0969da; --accent-fg:#fff; --danger:#cf222e; --danger-soft:#ffebe9; --ok-soft:#dafbe1; }
@media (prefers-color-scheme: dark) { :root { --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1; --line:#30363d;
  --soft:#151b23; --accent:#4493f8; --accent-fg:#0d1117; --danger:#f85149; --danger-soft:#2d1214; --ok-soft:#12261e; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
  font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif; }
a { color:var(--accent); }
header.top { border-bottom:1px solid var(--line); background:var(--soft); }
header.top .in { max-width:880px; margin:0 auto; padding:12px 20px; display:flex; gap:16px; align-items:center; flex-wrap:wrap; }
.brand { font-weight:700; font-size:1.15rem; color:var(--fg); text-decoration:none; }
.brand small { font-weight:400; color:var(--muted); font-size:.85rem; margin-left:6px; }
.spacer { flex:1; }
.who { color:var(--muted); font-size:.9rem; }
main { max-width:880px; margin:0 auto; padding:28px 20px 80px; }
h1 { font-size:1.6rem; line-height:1.3; margin:0 0 6px; letter-spacing:-.01em; word-break:break-word; }
h2 { font-size:1.15rem; margin:36px 0 12px; }
.meta { color:var(--muted); font-size:.9rem; }
.btn { display:inline-block; border:1px solid var(--line); background:var(--soft); color:var(--fg); border-radius:8px;
  padding:7px 14px; font:inherit; font-size:.92rem; text-decoration:none; cursor:pointer; white-space:nowrap; }
.btn:hover { border-color:var(--muted); }
.btn.primary { background:var(--accent); border-color:var(--accent); color:var(--accent-fg); font-weight:600; }
.btn.danger { color:var(--danger); }
.btn.small { padding:3px 10px; font-size:.82rem; }
form.inline { display:inline; margin:0; }
.search { display:flex; gap:8px; margin:0 0 20px; }
input[type=text], input[type=url], input[type=search], textarea { width:100%; font:inherit; color:var(--fg);
  background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:8px 12px; }
input:focus, textarea:focus { outline:2px solid var(--accent); outline-offset:-1px; }
textarea { min-height:160px; resize:vertical; }
label { display:block; font-weight:600; margin:18px 0 6px; }
label .hint { font-weight:400; color:var(--muted); font-size:.85rem; margin-left:6px; }
ul.posts { list-style:none; margin:0; padding:0; border:1px solid var(--line); border-radius:10px; overflow:hidden; }
ul.posts li { border-top:1px solid var(--line); }
ul.posts li:first-child { border-top:0; }
ul.posts a.row { display:block; padding:14px 18px; color:var(--fg); text-decoration:none; }
ul.posts a.row:hover { background:var(--soft); }
.row .t { font-weight:600; font-size:1.05rem; word-break:break-word; }
.links { display:flex; gap:8px; flex-wrap:wrap; margin:18px 0; }
.desc { white-space:pre-wrap; word-break:break-word; border:1px solid var(--line); border-radius:10px; padding:16px 18px; background:var(--soft); }
.actions { display:flex; gap:8px; margin-top:14px; }
ul.comments { list-style:none; padding:0; margin:0; }
ul.comments li { border-bottom:1px solid var(--line); padding:12px 0; }
.cbody { white-space:pre-wrap; word-break:break-word; margin-top:4px; }
.notice { border:1px solid var(--line); border-radius:10px; padding:12px 16px; margin:0 0 20px; background:var(--soft); }
.notice.error { border-color:var(--danger); background:var(--danger-soft); }
.notice.ok { background:var(--ok-soft); }
.pager { display:flex; gap:8px; align-items:center; justify-content:center; margin-top:20px; color:var(--muted); }
.empty { color:var(--muted); padding:28px; text-align:center; border:1px dashed var(--line); border-radius:10px; }
footer { color:var(--muted); font-size:.85rem; text-align:center; padding:24px; }
"""


def _e(s: object) -> str:
    return escape(str(s), quote=True)


def _date(iso: str) -> str:
    return iso[:16].replace("T", " ")


def _ext_link(url: str, label: str) -> str:
    # core가 http/https만 받으므로 javascript: 같은 주소는 들어올 수 없다. 그래도 이스케이프한다.
    return f'<a class="btn" href="{_e(url)}" target="_blank" rel="noopener noreferrer nofollow">{_e(label)} ↗</a>'


class Page:
    def __init__(self, user: str | None, csrf: str) -> None:
        self.user = (user or "").strip() or None
        self.csrf = csrf

    def token(self) -> str:
        return f'<input type="hidden" name="csrf" value="{_e(self.csrf)}">'

    def layout(self, title: str, body: str, notice: str = "") -> str:
        who = (
            f'작성자 <strong>{_e(self.user)}</strong>'
            if self.user
            else "읽기 전용 · BOARD_USER 없음"
        )
        new = '<a class="btn primary" href="/posts/new">서비스 소개하기</a>' if self.user else ""
        return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)} · board</title><style>{CSS}</style></head>
<body>
<header class="top"><div class="in">
  <a class="brand" href="/">board<small>웹 서비스 소개 게시판</small></a>
  <span class="spacer"></span><span class="who">{who}</span>{new}
</div></header>
<main>{notice}{body}</main>
<footer>로컬 전용 화면 · {HOST} · 데이터는 BOARD_DB에 저장됩니다</footer>
</body></html>"""

    @staticmethod
    def notice(text: str, kind: str = "error") -> str:
        return f'<div class="notice {kind}" role="alert">{_e(text)}</div>'

    def list_page(self, r: PostList, query: str) -> str:
        search = f"""<form class="search" method="get" action="/">
  <input type="search" name="q" value="{_e(query)}" placeholder="서비스 이름이나 설명으로 찾기" aria-label="검색어">
  <button class="btn" type="submit">찾기</button>
</form>"""
        if query:
            head = f'<p class="meta">"{_e(query)}" 검색 결과 {r.total}개 · <a href="/">전체 보기</a></p>'
        else:
            head = f'<p class="meta">소개된 서비스 {r.total}개</p>'
        if not r.items:
            items = '<div class="empty">아직 소개된 서비스가 없습니다.</div>' if not query else '<div class="empty">찾는 서비스가 없습니다.</div>'
        else:
            rows = "".join(
                f'<li><a class="row" href="/posts/{p.id}"><div class="t">{_e(p.title)}</div>'
                f'<div class="meta">#{p.id} · {_e(p.author)} · {_date(p.created_at)} UTC · 댓글 {p.comment_count}</div></a></li>'
                for p in r.items
            )
            items = f'<ul class="posts">{rows}</ul>'
        pages = max(1, -(-r.total // r.size))
        pager = ""
        if pages > 1:
            def link(n: int, label: str) -> str:
                qs = urlencode({k: v for k, v in (("q", query), ("page", n)) if v})
                return f'<a class="btn small" href="/?{qs}">{label}</a>'
            prev = link(r.page - 1, "← 이전") if r.page > 1 else ""
            nxt = link(r.page + 1, "다음 →") if r.page < pages else ""
            pager = f'<nav class="pager">{prev}<span>{r.page} / {pages}</span>{nxt}</nav>'
        return self.layout("목록", f"<h1>소개된 웹 서비스</h1>{head}{search}{items}{pager}")

    def detail_page(self, p: PostDetail, notice: str = "") -> str:
        mine = self.user is not None and self.user == p.author
        edited = f" · 수정 {_date(p.updated_at)}" if p.updated_at else ""
        owner = (
            f'<div class="actions"><a class="btn" href="/posts/{p.id}/edit">수정</a>'
            f'<a class="btn danger" href="/posts/{p.id}/delete">삭제</a></div>'
            if mine
            else ""
        )
        comments = "".join(
            f'<li><div class="meta">#{c.id} · <strong>{_e(c.author)}</strong> · {_date(c.created_at)} UTC'
            + (
                f' <form class="inline" method="post" action="/comments/{c.id}/delete">{self.token()}'
                f'<input type="hidden" name="post_id" value="{p.id}">'
                f'<button class="btn small danger" type="submit">삭제</button></form>'
                if self.user == c.author
                else ""
            )
            + f'</div><div class="cbody">{_e(c.body)}</div></li>'
            for c in p.comments
        )
        more = (
            f'<p class="meta">댓글이 많아 앞의 {len(p.comments)}개만 보입니다.</p>'
            if p.comment_count > len(p.comments)
            else ""
        )
        form = (
            f'<form method="post" action="/posts/{p.id}/comments">{self.token()}'
            f'<label for="body">댓글 쓰기<span class="hint">1~{COMMENT_BODY_MAX}자</span></label>'
            f'<textarea id="body" name="body" maxlength="{COMMENT_BODY_MAX}" required style="min-height:80px"></textarea>'
            f'<div class="actions"><button class="btn primary" type="submit">댓글 달기</button></div></form>'
            if self.user
            else '<p class="meta">BOARD_USER를 지정하면 댓글을 쓸 수 있습니다.</p>'
        )
        body = f"""<p class="meta"><a href="/">← 목록</a></p>
<h1>{_e(p.title)}</h1>
<p class="meta">#{p.id} · {_e(p.author)} · {_date(p.created_at)} UTC{edited}</p>
<div class="links">{_ext_link(p.github_url, "GitHub")}{_ext_link(p.demo_url, "데모 영상")}{_ext_link(p.deploy_url, "배포 사이트")}</div>
<div class="desc">{_e(p.description)}</div>
{owner}
<h2>댓글 {p.comment_count}개</h2>
<ul class="comments">{comments}</ul>{more}
{form}"""
        return self.layout(p.title, body, notice)

    def form_page(self, post: Post | None, values: Mapping[str, str], notice: str = "") -> str:
        editing = post is not None
        action = f"/posts/{post.id}/edit" if post else "/posts"
        title = "소개 글 수정" if editing else "서비스 소개하기"

        def field(name: str, label: str, max_len: int, example: str) -> str:
            kind = "text" if name == "title" else "url"
            return (
                f'<label for="{name}">{label}<span class="hint">필수 · 예: {_e(example)}</span></label>'
                f'<input id="{name}" name="{name}" type="{kind}" maxlength="{max_len}" required value="{_e(values.get(name, ""))}">'
            )

        parts = [field(n, label, m, ex) for n, _, label, m, ex in FIELDS[:1]]
        parts.append(
            f'<label for="description">설명<span class="hint">필수 · 1~{DESCRIPTION_MAX}자</span></label>'
            f'<textarea id="description" name="description" maxlength="{DESCRIPTION_MAX}" required>{_e(values.get("description", ""))}</textarea>'
        )
        parts += [field(n, label, m, ex) for n, _, label, m, ex in FIELDS[1:]]
        cancel = f"/posts/{post.id}" if post else "/"
        body = f"""<p class="meta"><a href="{cancel}">← 돌아가기</a></p>
<h1>{title}</h1>
<p class="meta">모든 항목이 필수입니다. 저자는 {_e(self.user or "")}(으)로 기록됩니다.</p>
<form method="post" action="{action}">{self.token()}{"".join(parts)}
<div class="actions"><button class="btn primary" type="submit">{"저장" if editing else "올리기"}</button>
<a class="btn" href="{cancel}">취소</a></div></form>"""
        return self.layout(title, body, notice)

    def confirm_delete_page(self, p: Post) -> str:
        body = f"""<h1>글을 삭제할까요?</h1>
<p><strong>#{p.id} {_e(p.title)}</strong> 글과 그 댓글이 목록에서 사라집니다. 되돌리는 기능은 없습니다.</p>
<form method="post" action="/posts/{p.id}/delete">{self.token()}
<div class="actions"><button class="btn danger" type="submit">삭제</button>
<a class="btn" href="/posts/{p.id}">취소</a></div></form>"""
        return self.layout("삭제 확인", body)

    def error_page(self, title: str, message: str) -> str:
        return self.layout(title, f'<h1>{_e(title)}</h1>{self.notice(message)}<p><a class="btn" href="/">목록으로</a></p>')


# --- 요청 처리 ---

STATUS = {NotFound: HTTPStatus.NOT_FOUND, Forbidden: HTTPStatus.FORBIDDEN, Invalid: HTTPStatus.BAD_REQUEST}


class BoardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, env: Mapping[str, str] | None = None) -> None:
        super().__init__((HOST, port), Handler)
        self.env = env
        self.csrf = secrets.token_urlsafe(32)

    @property
    def port(self) -> int:
        return self.server_address[1]

    def service(self) -> BoardService:
        # 요청마다 환경변수를 읽고, DB 연결은 repository가 호출마다 새로 연다.
        return BoardService.from_env(self.env)


class Handler(BaseHTTPRequestHandler):
    server: BoardServer
    server_version = "board-web"
    sys_version = ""

    # --- 공통 ---

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write(f"[board web] {self.address_string()} {fmt % args}\n")

    def _host_ok(self) -> bool:
        # DNS 리바인딩 방지: 이 서버 주소로 온 요청만 받는다.
        port = self.server.port
        return self.headers.get("Host", "") in (f"{HOST}:{port}", f"localhost:{port}")

    def _page(self) -> Page:
        return Page(self.server.service().user, self.server.csrf)

    def _send(self, html: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _error(self, e: BoardError) -> None:
        status = STATUS.get(type(e), HTTPStatus.BAD_REQUEST)
        title = {HTTPStatus.NOT_FOUND: "찾을 수 없음", HTTPStatus.FORBIDDEN: "권한 없음"}.get(status, "잘못된 요청")
        self._send(self._page().error_page(title, f"{e.message} {next_action(e)}"), status)

    def _form(self) -> dict[str, str] | None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self._send(self._page().error_page("너무 큰 요청", "입력이 너무 깁니다."), HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return None
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
        if not hmac.compare_digest(form.get("csrf", ""), self.server.csrf):
            self._send(self._page().error_page("요청 거부", "페이지가 오래됐거나 다른 사이트에서 온 요청입니다. 새로 고친 뒤 다시 시도하세요."), HTTPStatus.FORBIDDEN)
            return None
        return form

    # --- GET ---

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        if not self._host_ok():
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid Host")
            return
        url = urlsplit(self.path)
        qs = {k: v[0] for k, v in parse_qs(url.query).items()}
        svc = self.server.service()
        page = Page(svc.user, self.server.csrf)
        try:
            if url.path == "/":
                query = qs.get("q", "").strip()
                try:
                    n = max(1, int(qs.get("page", "1")))
                except ValueError:
                    n = 1
                self._send(page.list_page(svc.list_posts(query=query or None, page=n, size=PAGE_SIZE), query))
            elif url.path == "/posts/new":
                svc.require_user()
                self._send(page.form_page(None, {}))
            elif m := re.fullmatch(r"/posts/(\d+)", url.path):
                notice = page.notice("저장했습니다.", "ok") if qs.get("saved") else ""
                self._send(page.detail_page(svc.get_post(int(m[1])), notice))
            elif m := re.fullmatch(r"/posts/(\d+)/edit", url.path):
                post = svc.owned_post(int(m[1]), "수정")
                values = {name: getattr(post, attr) for name, attr, *_ in FIELDS} | {"description": post.description}
                self._send(page.form_page(post, values))
            elif m := re.fullmatch(r"/posts/(\d+)/delete", url.path):
                post = svc.owned_post(int(m[1]), "삭제")
                self._send(page.confirm_delete_page(post))
            else:
                self._send(page.error_page("찾을 수 없음", "없는 주소입니다."), HTTPStatus.NOT_FOUND)
        except BoardError as e:
            self._error(e)

    # --- POST ---

    def do_POST(self) -> None:
        if not self._host_ok():
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid Host")
            return
        form = self._form()
        if form is None:
            return
        path = urlsplit(self.path).path
        svc = self.server.service()
        page = Page(svc.user, self.server.csrf)
        fields = {attr: form.get(name, "") for name, attr, *_ in FIELDS} | {"description": form.get("description", "")}
        try:
            if path == "/posts":
                try:
                    post = svc.create_post(**fields)
                except Invalid as e:
                    self._send(page.form_page(None, form, page.notice(f"{e.message} {next_action(e)}")), HTTPStatus.BAD_REQUEST)
                    return
                self._redirect(f"/posts/{post.id}?saved=1")
            elif m := re.fullmatch(r"/posts/(\d+)/edit", path):
                pid = int(m[1])
                try:
                    svc.update_post(pid, **fields)
                except Invalid as e:
                    post = svc.get_post(pid)
                    self._send(page.form_page(post, form, page.notice(f"{e.message} {next_action(e)}")), HTTPStatus.BAD_REQUEST)
                    return
                self._redirect(f"/posts/{pid}?saved=1")
            elif m := re.fullmatch(r"/posts/(\d+)/delete", path):
                svc.delete_post(int(m[1]))
                self._redirect("/")
            elif m := re.fullmatch(r"/posts/(\d+)/comments", path):
                pid = int(m[1])
                try:
                    svc.add_comment(pid, form.get("body", ""))
                except Invalid as e:
                    self._send(page.detail_page(svc.get_post(pid), page.notice(f"{e.message} {next_action(e)}")), HTTPStatus.BAD_REQUEST)
                    return
                self._redirect(f"/posts/{pid}")
            elif m := re.fullmatch(r"/comments/(\d+)/delete", path):
                svc.delete_comment(int(m[1]))
                back = form.get("post_id", "")
                self._redirect(f"/posts/{quote(back)}" if back.isdigit() else "/")
            else:
                self._send(page.error_page("찾을 수 없음", "없는 주소입니다."), HTTPStatus.NOT_FOUND)
        except BoardError as e:
            self._error(e)


def serve(port: int = DEFAULT_PORT, open_browser: bool = False) -> int:
    try:
        server = BoardServer(port)
    except OSError as e:
        print(f"오류: {HOST}:{port}에서 서버를 열 수 없습니다({e.strerror}). --port로 다른 번호를 지정하세요.", file=sys.stderr)
        return 1
    url = f"http://{HOST}:{server.port}/"
    user = server.service().user
    print(f"board 웹 화면: {url}", file=sys.stderr)
    print(f"작성자: {user}" if user else "BOARD_USER가 없어 읽기 전용으로 엽니다.", file=sys.stderr)
    print("끝내려면 Ctrl+C", file=sys.stderr)
    if open_browser:
        import webbrowser

        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0

"""CLI 어댑터: 명령 해석, 출력 형식, core 오류 변환만 담당한다.

게시판 규칙(검증, 권한, 삭제 처리)은 모두 core가 맡는다. MCP 서버와 같은 DB를 쓴다.
"""

import argparse
import json
import sys
from collections.abc import Sequence

from pydantic import BaseModel

from board.core.errors import BoardError, Forbidden, Invalid, NotFound
from board.core.models import Comment, Deleted, Post, PostDetail, PostList
from board.core.service import BoardService

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


def next_action(e: BoardError) -> str:
    if isinstance(e, NotFound):
        if e.kind == "post":
            return "board list로 번호를 확인하세요."
        return "board show <글 번호>로 댓글 번호를 확인하세요."
    if isinstance(e, Forbidden):
        if e.reason in ("no_user", "invalid_user"):
            return "환경변수 BOARD_USER에 작성자 이름(1~20자)을 지정하세요."
        if e.kind == "post":
            return "본인 글만 수정·삭제할 수 있습니다. 의견은 board comment로 남기세요."
        return "본인 댓글만 삭제할 수 있습니다."
    if isinstance(e, Invalid):
        return {
            "page": "--page 1부터 다시 조회하세요.",
            "size": "--size를 1~50 사이로 다시 조회하세요.",
            "update_fields": "--title, --description, --github, --demo, --deploy 중 하나 이상을 주세요.",
            "github_url": "https://github.com/소유자/저장소 형식으로 다시 입력하세요.",
            "demo_url": "데모 영상 주소(예: YouTube 링크)를 http/https로 다시 입력하세요.",
            "deploy_url": "서비스가 배포된 주소를 http/https로 다시 입력하세요.",
        }.get(e.field, "길이를 맞춰 다시 입력하세요.")
    return "입력을 확인하고 다시 시도하세요."


# --- 출력 ---


def _date(iso: str) -> str:
    # 2026-12-22T00:19:13.353607+00:00 -> 2026-12-22 00:19 (UTC)
    return iso[:16].replace("T", " ")


def _width(s: str) -> int:
    # 한글 등 전각 문자는 터미널에서 두 칸을 차지한다.
    return sum(2 if ord(ch) > 0x1100 else 1 for ch in s)


def _pad(s: str, width: int) -> str:
    return s + " " * max(0, width - _width(s))


def _cut(s: str, width: int) -> str:
    out, w = "", 0
    for ch in s:
        cw = _width(ch)
        if w + cw > width - 1:
            return out + "…"
        out, w = out + ch, w + cw
    return out


def render_list(r: PostList) -> str:
    if not r.items:
        return f"글이 없습니다. (전체 {r.total}개, {r.page}쪽)"
    rows = [("번호", "서비스 이름", "저자", "작성일(UTC)", "댓글")]
    rows += [
        (str(p.id), _cut(p.title, 40), p.author, _date(p.created_at), str(p.comment_count))
        for p in r.items
    ]
    widths = [max(_width(row[i]) for row in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(_pad(c, widths[i]) for i, c in enumerate(row)).rstrip() for row in rows]
    pages = max(1, -(-r.total // r.size))
    lines.append(f"\n{r.page}/{pages}쪽 · 전체 {r.total}개")
    return "\n".join(lines)


def render_post(p: Post) -> str:
    lines = [
        f"[{p.id}] {p.title}",
        f"저자     {p.author}",
        f"작성일   {_date(p.created_at)} UTC" + (f" (수정 {_date(p.updated_at)})" if p.updated_at else ""),
        f"GitHub   {p.github_url}",
        f"데모     {p.demo_url}",
        f"배포     {p.deploy_url}",
        "",
        p.description,
    ]
    if isinstance(p, PostDetail):
        lines += ["", f"댓글 {p.comment_count}개" + (f" (앞의 {len(p.comments)}개만 표시)" if p.comment_count > len(p.comments) else "")]
        lines += [f"  #{c.id} {c.author} · {_date(c.created_at)}  {c.body}" for c in p.comments]
    return "\n".join(lines)


def render(result: BaseModel, as_json: bool, command: str = "") -> str:
    if as_json:
        return json.dumps(result.model_dump(), ensure_ascii=False, indent=2)
    if isinstance(result, PostList):
        return render_list(result)
    if isinstance(result, Post):
        return render_post(result)
    if isinstance(result, Comment):
        return f"{result.post_id}번 글에 댓글 #{result.id}을 달았습니다."
    if isinstance(result, Deleted):
        kind = "댓글" if command == "delete-comment" else "글"
        return f"{result.id}번 {kind}을 삭제했습니다."
    return str(result)


# --- 명령 ---


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="board",
        description="웹 서비스 소개 게시판 CLI. 작성자는 BOARD_USER, DB는 BOARD_DB 환경변수로 정한다.",
    )
    p.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    sub = p.add_subparsers(dest="command", required=True, metavar="<명령>")

    ls = sub.add_parser("list", help="소개 글 목록(최신순)과 검색")
    ls.add_argument("-q", "--query", help="서비스 이름·설명에서 찾을 단어")
    ls.add_argument("--page", type=int, default=1, help="쪽 번호(기본 1)")
    ls.add_argument("--size", type=int, default=20, help="쪽당 글 수, 1~50(기본 20)")

    show = sub.add_parser("show", help="글 하나와 댓글 보기")
    show.add_argument("post_id", type=int, help="글 번호")

    create = sub.add_parser("create", help="서비스 소개 글 올리기(모든 항목 필수)")
    create.add_argument("--title", required=True, help="서비스 이름, 1~100자")
    create.add_argument("--description", required=True, help="설명, 1~10000자")
    create.add_argument("--github", required=True, help="GitHub 저장소 주소(github.com)")
    create.add_argument("--demo", required=True, help="데모 영상 주소")
    create.add_argument("--deploy", required=True, help="배포 주소")

    update = sub.add_parser("update", help="본인 글의 일부 항목 수정")
    update.add_argument("post_id", type=int, help="글 번호")
    update.add_argument("--title", help="새 서비스 이름")
    update.add_argument("--description", help="새 설명")
    update.add_argument("--github", help="새 GitHub 주소")
    update.add_argument("--demo", help="새 데모 영상 주소")
    update.add_argument("--deploy", help="새 배포 주소")

    delete = sub.add_parser("delete", help="본인 글 삭제")
    delete.add_argument("post_id", type=int, help="글 번호")
    delete.add_argument("-y", "--yes", action="store_true", help="확인 없이 삭제")

    comment = sub.add_parser("comment", help="글에 댓글 달기")
    comment.add_argument("post_id", type=int, help="글 번호")
    comment.add_argument("body", help="댓글 내용, 1~1000자")

    uncomment = sub.add_parser("delete-comment", help="본인 댓글 삭제")
    uncomment.add_argument("comment_id", type=int, help="댓글 번호")
    uncomment.add_argument("-y", "--yes", action="store_true", help="확인 없이 삭제")

    token = sub.add_parser("token", help="API 서버에 로그인해 MCP용 토큰 받기")
    token.add_argument("--api", default="http://127.0.0.1:8000", help="API 서버 주소(기본 http://127.0.0.1:8000)")
    token.add_argument("--username", required=True, help="아이디")

    web = sub.add_parser("web", help="로컬 웹 화면 띄우기(127.0.0.1)")
    web.add_argument("--port", type=int, default=8765, help="포트(기본 8765, 0이면 빈 포트)")
    web.add_argument("--open", action="store_true", help="브라우저로 바로 열기")

    return p


def _confirm(what: str, yes: bool) -> bool:
    if yes:
        return True
    if not sys.stdin.isatty():
        print(f"{what}을 삭제하려면 --yes를 붙이세요.", file=sys.stderr)
        return False
    try:
        answer = input(f"{what}을 삭제할까요? [y/N] ").strip().lower()
    except EOFError:
        print(file=sys.stderr)
        return False
    return answer in ("y", "yes")


def run(args: argparse.Namespace, svc: BoardService) -> BaseModel | None:
    match args.command:
        case "list":
            return svc.list_posts(query=args.query, page=args.page, size=args.size)
        case "show":
            return svc.get_post(args.post_id)
        case "create":
            return svc.create_post(
                title=args.title,
                description=args.description,
                github_url=args.github,
                demo_url=args.demo,
                deploy_url=args.deploy,
            )
        case "update":
            return svc.update_post(
                args.post_id,
                title=args.title,
                description=args.description,
                github_url=args.github,
                demo_url=args.demo,
                deploy_url=args.deploy,
            )
        case "delete":
            if not _confirm(f"{args.post_id}번 글", args.yes):
                return None
            return svc.delete_post(args.post_id)
        case "comment":
            return svc.add_comment(args.post_id, args.body)
        case "delete-comment":
            if not _confirm(f"{args.comment_id}번 댓글", args.yes):
                return None
            return svc.delete_comment(args.comment_id)
    raise AssertionError(args.command)


def issue_token(api: str, username: str, password: str | None = None) -> int:
    """비밀번호는 화면에 보이지 않게 받고, 토큰만 stdout에 쓴다(다른 메시지는 stderr)."""
    import getpass

    import httpx

    from board.client import Unavailable, error_from_response

    if password is None:
        password = getpass.getpass(f"{username} 비밀번호: ")
    url = api.rstrip("/")
    try:
        r = httpx.post(f"{url}/api/auth/login", json={"username": username, "password": password}, timeout=10)
    except httpx.HTTPError as e:
        err: BoardError = Unavailable(url, type(e).__name__)
        print(f"오류: {err.message} board-api가 켜져 있는지, --api 주소가 맞는지 확인하세요.", file=sys.stderr)
        return EXIT_ERROR
    if not r.is_success:
        print(f"오류: {error_from_response(r, url).message}", file=sys.stderr)
        return EXIT_ERROR
    print(r.json()["token"])
    print("이 토큰을 플러그인 설정 board_token(또는 BOARD_TOKEN)에 넣으세요. 비밀번호처럼 다루세요.", file=sys.stderr)
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    # 글에 터미널 인코딩(cp949 등)으로 못 쓰는 문자가 있어도 죽지 않게 한다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    if args.command == "token":
        return issue_token(args.api, args.username)
    if args.command == "web":
        from board.web import serve

        return serve(port=args.port, open_browser=args.open)
    try:
        result = run(args, BoardService.from_env())
    except BoardError as e:
        print(f"오류: {e.message} {next_action(e)}", file=sys.stderr)
        return EXIT_ERROR
    if result is None:
        print("취소했습니다.", file=sys.stderr)
        return EXIT_ERROR
    print(render(result, args.json, args.command))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

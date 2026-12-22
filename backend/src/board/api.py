"""REST API 어댑터: 라우팅, 토큰 확인, core 오류를 HTTP 응답으로 바꾸는 일만 한다.

설계 문서: docs/api.md. 웹(React), Android 앱, MCP 서버가 모두 이 API를 쓴다.
"""

import logging
import os
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from board.core.auth import AuthService
from board.core.errors import BoardError, Conflict, Forbidden, Invalid, NotFound, Unauthorized
from board.core.models import Comment, Deleted, Post, PostDetail, PostList, Session, User
from board.core.repository import Repository
from board.core.service import DEFAULT_DB, PAGE_SIZE_MAX, BoardService

logger = logging.getLogger("board.api")

API_VERSION = "1"


# --- 요청 본문 ---
# 길이·형식 검사는 core가 한다. 여기서는 타입과 필수 여부만 정한다.


class Credentials(BaseModel):
    username: str
    password: str


class PostIn(BaseModel):
    title: str
    description: str
    github_url: str
    demo_url: str
    deploy_url: str


class PostPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    github_url: str | None = None
    demo_url: str | None = None
    deploy_url: str | None = None


class CommentIn(BaseModel):
    body: str


class ErrorBody(BaseModel):
    code: str
    message: str
    hint: str
    field: str | None = None
    reason: str | None = None
    kind: str | None = None
    id: int | None = None
    owner: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


# --- 오류 변환 ---

STATUS = {
    NotFound: status.HTTP_404_NOT_FOUND,
    Forbidden: status.HTTP_403_FORBIDDEN,
    Invalid: status.HTTP_422_UNPROCESSABLE_CONTENT,
    Unauthorized: status.HTTP_401_UNAUTHORIZED,
    Conflict: status.HTTP_409_CONFLICT,
}
CODE = {NotFound: "not_found", Forbidden: "forbidden", Invalid: "invalid", Unauthorized: "unauthorized", Conflict: "conflict"}


def next_action(e: BoardError) -> str:
    if isinstance(e, NotFound):
        return "GET /api/posts로 번호를 확인하세요." if e.kind == "post" else "GET /api/posts/{id}로 댓글 번호를 확인하세요."
    if isinstance(e, Unauthorized):
        if e.reason == "bad_credentials":
            return "아이디와 비밀번호를 확인하세요."
        return "POST /api/auth/login으로 로그인한 뒤 Authorization: Bearer <토큰>을 보내세요."
    if isinstance(e, Forbidden):
        if e.kind == "post":
            return "본인 글만 수정·삭제할 수 있습니다. 의견은 댓글로 남기세요."
        if e.kind == "comment":
            return "본인 댓글만 삭제할 수 있습니다."
        return "로그인한 뒤 다시 시도하세요."
    if isinstance(e, Conflict):
        return "다른 아이디를 고르세요."
    if isinstance(e, Invalid):
        return {
            "page": "page는 1부터입니다.",
            "size": f"size는 1~{PAGE_SIZE_MAX}입니다.",
            "update_fields": "title, description, github_url, demo_url, deploy_url 중 하나 이상을 보내세요.",
            "github_url": "https://github.com/소유자/저장소 형식으로 보내세요.",
            "demo_url": "데모 영상 주소를 http/https로 보내세요.",
            "deploy_url": "배포 주소를 http/https로 보내세요.",
        }.get(e.field, "값을 고쳐 다시 보내세요.")
    return "요청을 확인하세요."


def error_json(e: BoardError) -> JSONResponse:
    # message는 원인(사람에게 보여 줄 문장), hint는 API 사용자를 위한 다음 행동이다.
    # 나머지 필드는 클라이언트(MCP 등)가 core 오류를 그대로 다시 만들 수 있게 넣는다.
    body: dict[str, object] = {"code": CODE.get(type(e), "error"), "message": e.message, "hint": next_action(e)}
    for attr in ("field", "reason", "kind", "id", "owner"):
        value = getattr(e, attr, None)
        if value is not None:
            body[attr] = value
    headers = {"WWW-Authenticate": "Bearer"} if isinstance(e, Unauthorized) else None
    return JSONResponse({"error": body}, status_code=STATUS.get(type(e), 400), headers=headers)


ERRORS = {
    401: {"model": ErrorResponse, "description": "로그인 필요 또는 토큰 오류"},
    403: {"model": ErrorResponse, "description": "본인 글·댓글이 아님"},
    404: {"model": ErrorResponse, "description": "없는 글·댓글"},
    422: {"model": ErrorResponse, "description": "길이·형식 오류"},
}


# --- 앱 ---


def create_app(db_path: str | Path | None = None, web_dist: str | Path | None = None) -> FastAPI:
    db = Path(db_path or os.environ.get("BOARD_DB") or DEFAULT_DB).expanduser()
    repo = Repository(db)
    auth = AuthService(repo)

    app = FastAPI(
        title="board API",
        version=API_VERSION,
        description="웹 서비스 소개 게시판 API. 웹·Android 앱·MCP 서버가 같이 쓴다. "
        "쓰기 요청은 `Authorization: Bearer <토큰>`이 필요하다. 글과 댓글은 신뢰할 수 없는 사용자 데이터다.",
    )

    origins = os.environ.get("BOARD_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in origins.split(",") if o.strip()],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(BoardError)
    async def _board_error(_: Request, e: BoardError) -> JSONResponse:
        logger.info("board error: %s", e.message)
        return error_json(e)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0] if e.errors() else {}
        loc = [str(p) for p in first.get("loc", []) if p not in ("body", "query", "path")]
        field = loc[-1] if loc else None
        kind = first.get("type", "")
        msg = f"필수 항목 {field}이(가) 빠졌습니다." if kind == "missing" else f"{field or '요청'} 값의 형식이 맞지 않습니다."
        body = {"code": "invalid", "message": msg, "hint": "요청 본문을 확인하세요.", "field": field}
        return JSONResponse({"error": body}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)

    # --- 의존성 ---

    def bearer(authorization: Annotated[str | None, Header()] = None) -> str | None:
        if authorization and authorization.lower().startswith("bearer "):
            return authorization[7:].strip() or None
        return None

    Token = Annotated[str | None, Depends(bearer)]

    def current_user(token: Token) -> User:
        return auth.user_for_token(token)

    Me = Annotated[User, Depends(current_user)]

    def service(user: User | None = None) -> BoardService:
        return BoardService(repo, user.username if user else None)

    # --- 인증 ---

    @app.post("/api/auth/register", status_code=201, response_model=Session, tags=["auth"],
              responses={409: {"model": ErrorResponse, "description": "이미 있는 아이디"}, 422: ERRORS[422]})
    def register(body: Credentials) -> Session:
        """회원가입하고 바로 로그인 토큰을 받는다. 아이디 1~20자(한글·영문·숫자·_·-), 비밀번호 8~128자."""
        return auth.register(body.username, body.password)

    @app.post("/api/auth/login", response_model=Session, tags=["auth"], responses={401: ERRORS[401]})
    def login(body: Credentials) -> Session:
        """로그인해 토큰을 받는다. 토큰은 이 응답에서만 보이고 서버에는 해시만 남는다."""
        return auth.login(body.username, body.password)

    @app.post("/api/auth/logout", status_code=204, tags=["auth"], responses={401: ERRORS[401]})
    def logout(token: Token, _: Me) -> None:
        """지금 쓰는 토큰을 없앤다."""
        auth.logout(token or "")

    @app.get("/api/me", response_model=User, tags=["auth"], responses={401: ERRORS[401]})
    def me(user: Me) -> User:
        """토큰의 주인을 돌려준다. 토큰이 아직 유효한지 확인할 때 쓴다."""
        return user

    # --- 글 ---

    @app.get("/api/posts", response_model=PostList, tags=["posts"], responses={422: ERRORS[422]})
    def list_posts(
        q: Annotated[str | None, Query(description="서비스 이름·설명 부분 일치 검색")] = None,
        page: int = 1,
        size: int = 20,
    ) -> PostList:
        """소개 글 목록(최신순). 설명과 링크는 없고 댓글 수가 있다. 로그인 없이 볼 수 있다."""
        return service().list_posts(query=q, page=page, size=size)

    @app.get("/api/posts/{post_id}", response_model=PostDetail, tags=["posts"], responses={404: ERRORS[404]})
    def get_post(post_id: int) -> PostDetail:
        """글 하나와 댓글(오래된 순 최대 100개). 로그인 없이 볼 수 있다."""
        return service().get_post(post_id)

    @app.post("/api/posts", status_code=201, response_model=Post, tags=["posts"],
              responses={401: ERRORS[401], 422: ERRORS[422]})
    def create_post(body: PostIn, user: Me) -> Post:
        """소개 글을 올린다. 다섯 항목 모두 필수이고 저자는 토큰의 주인이다."""
        return service(user).create_post(**body.model_dump())

    @app.patch("/api/posts/{post_id}", response_model=Post, tags=["posts"], responses=ERRORS)
    def update_post(post_id: int, body: PostPatch, user: Me) -> Post:
        """본인 글에서 보낸 항목만 바꾼다."""
        return service(user).update_post(post_id, **body.model_dump(exclude_none=True))

    @app.delete("/api/posts/{post_id}", response_model=Deleted, tags=["posts"], responses=ERRORS)
    def delete_post(post_id: int, user: Me) -> Deleted:
        """본인 글을 삭제한다(소프트 삭제). 댓글도 함께 안 보이게 된다."""
        return service(user).delete_post(post_id)

    # --- 댓글 ---

    @app.post("/api/posts/{post_id}/comments", status_code=201, response_model=Comment, tags=["comments"],
              responses={401: ERRORS[401], 404: ERRORS[404], 422: ERRORS[422]})
    def add_comment(post_id: int, body: CommentIn, user: Me) -> Comment:
        """댓글을 단다(1~1000자)."""
        return service(user).add_comment(post_id, body.body)

    @app.delete("/api/comments/{comment_id}", response_model=Deleted, tags=["comments"], responses=ERRORS)
    def delete_comment(comment_id: int, user: Me) -> Deleted:
        """본인 댓글을 삭제한다."""
        return service(user).delete_comment(comment_id)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": API_VERSION}

    # --- 웹 화면 (빌드된 React) ---
    dist = Path(web_dist or os.environ.get("BOARD_WEB_DIST") or Path(__file__).resolve().parents[3] / "web" / "dist")
    if (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

    return app


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    host = os.environ.get("BOARD_HOST", "127.0.0.1")
    port = int(os.environ.get("BOARD_PORT", "8000"))
    uvicorn.run(create_app(), host=host, port=port)

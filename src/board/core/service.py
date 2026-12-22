import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from board.core.errors import Forbidden, Invalid, NotFound
from board.core.models import Comment, Deleted, Post, PostDetail, PostList
from board.core.repository import Repository

TITLE_MAX = 100
DESCRIPTION_MAX = 10000
URL_MAX = 500
GITHUB_HOSTS = {"github.com", "www.github.com"}
COMMENT_BODY_MAX = 1000
AUTHOR_MAX = 20
PAGE_SIZE_MAX = 50
COMMENTS_IN_DETAIL = 100

DEFAULT_DB = Path.home() / ".local" / "share" / "board" / "board.db"


def _clean(field: str, label: str, value: str, max_len: int) -> str:
    text = value.strip()
    if not 1 <= len(text) <= max_len:
        raise Invalid(field, f"{label}은 1~{max_len}자여야 합니다(현재 {len(text)}자).")
    return text


def _clean_url(field: str, label: str, value: str, *, github: bool = False) -> str:
    text = value.strip()
    if not text:
        raise Invalid(field, f"{label}는 필수입니다(현재 비어 있음).")
    if len(text) > URL_MAX:
        raise Invalid(field, f"{label}는 {URL_MAX}자 이하여야 합니다(현재 {len(text)}자).")
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Invalid(field, f"{label}는 http:// 또는 https://로 시작하는 주소여야 합니다(현재 '{text}').")
    if github and parts.hostname.lower() not in GITHUB_HOSTS:
        raise Invalid(field, f"{label}는 github.com 주소여야 합니다(현재 '{parts.hostname}').")
    return text


class BoardService:
    """검증, 권한, 업무 규칙을 담당한다."""

    def __init__(self, repo: Repository, user: str | None) -> None:
        self.repo = repo
        self.user = user

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "BoardService":
        env = os.environ if env is None else env
        db_path = env.get("BOARD_DB") or DEFAULT_DB
        return cls(Repository(Path(db_path).expanduser()), env.get("BOARD_USER"))

    # --- 내부 규칙 ---

    def _require_user(self) -> str:
        user = (self.user or "").strip()
        if not user:
            raise Forbidden("no_user", "BOARD_USER 환경변수가 없어 쓰기 작업을 할 수 없습니다.")
        if len(user) > AUTHOR_MAX:
            raise Forbidden(
                "invalid_user",
                f"BOARD_USER는 1~{AUTHOR_MAX}자여야 합니다(현재 {len(user)}자).",
            )
        return user

    def _existing_post(self, post_id: int) -> Post:
        post = self.repo.get_post(post_id)
        if post is None:
            raise NotFound("post", post_id)
        return post

    def _own_post(self, post_id: int, user: str, action: str) -> Post:
        post = self._existing_post(post_id)
        if post.author != user:
            raise Forbidden(
                "not_owner",
                f"{post_id}번 글은 {post.author}님의 글이라 {action}할 수 없습니다.",
                kind="post",
                id=post_id,
                owner=post.author,
            )
        return post

    # --- 화면용 확인 (쓰기 전에 폼을 보여 줄지 정할 때) ---

    def require_user(self) -> str:
        """쓰기가 가능한 작성자 이름을 돌려준다. 없으면 Forbidden."""
        return self._require_user()

    def owned_post(self, post_id: int, action: str) -> Post:
        """본인 글이면 돌려준다. 없으면 NotFound, 남의 글이면 Forbidden."""
        return self._own_post(post_id, self._require_user(), action)

    # --- 조회 ---

    def list_posts(self, query: str | None = None, page: int = 1, size: int = 20) -> PostList:
        if page < 1:
            raise Invalid("page", f"page는 1 이상이어야 합니다(현재 {page}).")
        if not 1 <= size <= PAGE_SIZE_MAX:
            raise Invalid("size", f"size는 1~{PAGE_SIZE_MAX}여야 합니다(현재 {size}).")
        q = (query or "").strip() or None
        items, total = self.repo.list_posts(q, limit=size, offset=(page - 1) * size)
        return PostList(items=items, page=page, size=size, total=total)

    def get_post(self, post_id: int) -> PostDetail:
        post = self._existing_post(post_id)
        comments, count = self.repo.list_comments(post_id, COMMENTS_IN_DETAIL)
        return PostDetail(**post.model_dump(), comments=comments, comment_count=count)

    # --- 쓰기 ---

    def create_post(
        self,
        title: str,
        description: str,
        github_url: str,
        demo_url: str,
        deploy_url: str,
    ) -> Post:
        user = self._require_user()
        fields = self._clean_post_fields(
            title=title,
            description=description,
            github_url=github_url,
            demo_url=demo_url,
            deploy_url=deploy_url,
        )
        post_id = self.repo.insert_post(author=user, **fields)
        return self._existing_post(post_id)

    def update_post(
        self,
        post_id: int,
        title: str | None = None,
        description: str | None = None,
        github_url: str | None = None,
        demo_url: str | None = None,
        deploy_url: str | None = None,
    ) -> Post:
        user = self._require_user()
        given = {
            k: v
            for k, v in {
                "title": title,
                "description": description,
                "github_url": github_url,
                "demo_url": demo_url,
                "deploy_url": deploy_url,
            }.items()
            if v is not None
        }
        if not given:
            raise Invalid("update_fields", "수정할 항목이 없습니다.")
        fields = self._clean_post_fields(**given)
        self._own_post(post_id, user, "수정")
        self.repo.update_post(post_id, **fields)
        return self._existing_post(post_id)

    @staticmethod
    def _clean_post_fields(**fields: str) -> dict[str, str]:
        cleaners = {
            "title": lambda v: _clean("title", "서비스 이름(제목)", v, TITLE_MAX),
            "description": lambda v: _clean("description", "설명", v, DESCRIPTION_MAX),
            "github_url": lambda v: _clean_url("github_url", "GitHub 링크", v, github=True),
            "demo_url": lambda v: _clean_url("demo_url", "데모 영상 링크", v),
            "deploy_url": lambda v: _clean_url("deploy_url", "배포 링크", v),
        }
        return {k: cleaners[k](v) for k, v in fields.items()}

    def delete_post(self, post_id: int) -> Deleted:
        user = self._require_user()
        self._own_post(post_id, user, "삭제")
        self.repo.soft_delete_post(post_id)
        return Deleted(id=post_id)

    def add_comment(self, post_id: int, body: str) -> Comment:
        user = self._require_user()
        body = _clean("body", "댓글", body, COMMENT_BODY_MAX)
        self._existing_post(post_id)
        comment_id = self.repo.insert_comment(post_id, body, user)
        comment = self.repo.get_comment(comment_id)
        assert comment is not None
        return comment

    def delete_comment(self, comment_id: int) -> Deleted:
        user = self._require_user()
        comment = self.repo.get_comment(comment_id)
        if comment is None:
            raise NotFound("comment", comment_id)
        if comment.author != user:
            raise Forbidden(
                "not_owner",
                f"{comment_id}번 댓글은 {comment.author}님의 댓글이라 삭제할 수 없습니다.",
                kind="comment",
                id=comment_id,
                owner=comment.author,
            )
        self.repo.soft_delete_comment(comment_id)
        return Deleted(id=comment_id)

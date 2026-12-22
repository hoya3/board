"""board API 클라이언트. BoardService와 같은 메서드와 같은 core 오류를 낸다.

MCP 서버는 BOARD_API_URL이 있으면 이 클라이언트로 API 서버를 거치고, 없으면 로컬 DB를 직접 쓴다.
"""

from collections.abc import Mapping
from typing import Any

import httpx

from board.core.errors import BoardError, Conflict, Forbidden, Invalid, NotFound, Unauthorized
from board.core.models import Comment, Deleted, Post, PostDetail, PostList

TIMEOUT = 10.0


class Unavailable(BoardError):
    """API 서버에 연결하지 못했거나 알 수 없는 응답을 받았을 때."""

    def __init__(self, url: str, detail: str) -> None:
        super().__init__(f"API 서버({url})에 연결하지 못했습니다({detail}).")
        self.url = url


def error_from_response(r: httpx.Response, url: str) -> BoardError:
    try:
        e: Mapping[str, Any] = r.json()["error"]
        code, message = e["code"], e["message"]
    except (ValueError, KeyError, TypeError):
        return Unavailable(url, f"HTTP {r.status_code}")
    match code:
        case "not_found" if e.get("kind") in ("post", "comment") and e.get("id") is not None:
            return NotFound(e["kind"], int(e["id"]))
        case "forbidden":
            return Forbidden(e.get("reason") or "not_owner", message, kind=e.get("kind"), id=e.get("id"), owner=e.get("owner"))
        case "unauthorized":
            return Unauthorized(e.get("reason") or "no_token", message)
        case "conflict":
            return Conflict(e.get("field") or "", message)
        case "invalid":
            return Invalid(e.get("field") or "", message)
    return BoardError(message)


class ApiBoard:
    def __init__(self, base_url: str, token: str | None = None, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = (token or "").strip() or None
        self._transport = transport

    def _request(self, method: str, path: str, **kw: Any) -> Any:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            with httpx.Client(base_url=self.base_url, timeout=TIMEOUT, transport=self._transport) as c:
                r = c.request(method, path, headers=headers, **kw)
        except httpx.HTTPError as e:
            raise Unavailable(self.base_url, type(e).__name__) from e
        if r.is_success:
            return r.json() if r.content else None
        raise error_from_response(r, self.base_url)

    def list_posts(self, query: str | None = None, page: int = 1, size: int = 20) -> PostList:
        params: dict[str, Any] = {"page": page, "size": size}
        if query:
            params["q"] = query
        return PostList.model_validate(self._request("GET", "/api/posts", params=params))

    def get_post(self, post_id: int) -> PostDetail:
        return PostDetail.model_validate(self._request("GET", f"/api/posts/{post_id}"))

    def create_post(self, title: str, description: str, github_url: str, demo_url: str, deploy_url: str) -> Post:
        body = {"title": title, "description": description, "github_url": github_url, "demo_url": demo_url, "deploy_url": deploy_url}
        return Post.model_validate(self._request("POST", "/api/posts", json=body))

    def update_post(self, post_id: int, **fields: str | None) -> Post:
        body = {k: v for k, v in fields.items() if v is not None}
        return Post.model_validate(self._request("PATCH", f"/api/posts/{post_id}", json=body))

    def delete_post(self, post_id: int) -> Deleted:
        return Deleted.model_validate(self._request("DELETE", f"/api/posts/{post_id}"))

    def add_comment(self, post_id: int, body: str) -> Comment:
        return Comment.model_validate(self._request("POST", f"/api/posts/{post_id}/comments", json={"body": body}))

    def delete_comment(self, comment_id: int) -> Deleted:
        return Deleted.model_validate(self._request("DELETE", f"/api/comments/{comment_id}"))

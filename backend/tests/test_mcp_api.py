"""MCP 서버의 API 모드: BOARD_API_URL이 있으면 실제 API 서버를 거친다."""

import socket
import threading
import time

import httpx
import pytest
import uvicorn
from mcp import Client

from board.api import create_app
from board.mcp_server import mcp

pytestmark = pytest.mark.anyio

LINKS = {
    "github_url": "https://github.com/owner/repo",
    "demo_url": "https://youtu.be/demo",
    "deploy_url": "https://example.com",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def api_url(tmp_path_factory):
    port = free_port()
    app = create_app(tmp_path_factory.mktemp("api") / "board.db", web_dist="no-web")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            httpx.get(url + "/api/health")
            break
        except httpx.HTTPError:
            time.sleep(0.05)
    yield url
    server.should_exit = True
    t.join(5)


def token(api_url: str, username: str) -> str:
    r = httpx.post(api_url + "/api/auth/register", json={"username": username, "password": "password123"})
    if r.status_code == 409:
        r = httpx.post(api_url + "/api/auth/login", json={"username": username, "password": "password123"})
    return r.json()["token"]


def text(result) -> str:
    return "".join(c.text for c in result.content if hasattr(c, "text"))


@pytest.fixture
def api_env(api_url, monkeypatch):
    monkeypatch.delenv("BOARD_USER", raising=False)
    monkeypatch.setenv("BOARD_API_URL", api_url)
    monkeypatch.setenv("BOARD_TOKEN", token(api_url, "alice"))
    return api_url


async def test_write_and_read_through_api(api_env):
    async with Client(mcp) as c:
        r = await c.call_tool("create_post", {"title": "API로 올린 글", "description": "MCP→API", **LINKS})
        assert not r.is_error, text(r)
        post = r.structured_content
        assert post["author"] == "alice"
        r = await c.call_tool("add_comment", {"post_id": post["id"], "body": "좋아요"})
        assert not r.is_error
        r = await c.call_tool("get_post", {"post_id": post["id"]})
        assert r.structured_content["comment_count"] == 1
    # 같은 글이 API에서도 보인다.
    assert httpx.get(f"{api_env}/api/posts/{post['id']}").json()["title"] == "API로 올린 글"


async def test_no_token_asks_for_token(api_env, monkeypatch):
    monkeypatch.delenv("BOARD_TOKEN")
    async with Client(mcp) as c:
        r = await c.call_tool("list_posts", {})
        assert not r.is_error
        r = await c.call_tool("create_post", {"title": "t", "description": "d", **LINKS})
    assert r.is_error
    assert "로그인이 필요합니다." in text(r) and "BOARD_TOKEN" in text(r)


async def test_others_post_is_rejected_with_same_message(api_env, monkeypatch):
    bob = token(api_env, "bob")
    pid = httpx.post(f"{api_env}/api/posts", json={"title": "밥의 글", "description": "d", **LINKS},
                     headers={"Authorization": f"Bearer {bob}"}).json()["id"]
    async with Client(mcp) as c:
        r = await c.call_tool("delete_post", {"post_id": pid})
        assert r.is_error
        assert f"{pid}번 글은 bob님의 글이라 삭제할 수 없습니다. 본인 글만 수정·삭제할 수 있습니다." in text(r)
        r = await c.call_tool("get_post", {"post_id": 9999})
        assert "9999번 글이 없습니다. list_posts로 번호를 확인하세요." in text(r)
        r = await c.call_tool("create_post", {"title": "t", "description": "d", **LINKS, "github_url": "https://gitlab.com/a/b"})
        assert "github.com 주소여야 합니다" in text(r)


async def test_server_down(monkeypatch):
    monkeypatch.setenv("BOARD_API_URL", f"http://127.0.0.1:{free_port()}")
    async with Client(mcp) as c:
        r = await c.call_tool("list_posts", {})
    assert r.is_error
    assert "연결하지 못했습니다" in text(r) and "board-api" in text(r)

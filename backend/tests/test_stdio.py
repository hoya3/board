"""실제 실행 파일(board-mcp)을 stdio로 띄우는 통합 테스트."""

import os
import shutil
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(shutil.which("uv") is None, reason="uv가 없음"),
]

PROJECT_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_board_mcp_over_stdio(tmp_path):
    params = StdioServerParameters(
        command="uv",
        args=["run", "--directory", str(PROJECT_DIR), "board-mcp"],
        env={**os.environ, "BOARD_DB": str(tmp_path / "board.db"), "BOARD_USER": "stdio-test"},
    )
    async with Client(params) as c:
        tools = {t.name for t in (await c.list_tools()).tools}
        assert tools == {
            "list_posts", "get_post", "create_post", "update_post",
            "delete_post", "add_comment", "delete_comment",
        }
        r = await c.call_tool(
            "create_post",
            {
                "title": "stdio",
                "description": "연결 확인",
                "github_url": "https://github.com/owner/repo",
                "demo_url": "https://youtu.be/demo",
                "deploy_url": "https://example.com",
            },
        )
        assert r.is_error is False
        r = await c.call_tool("list_posts", {"query": "연결"})
        assert r.structured_content["total"] == 1
    assert (tmp_path / "board.db").exists()

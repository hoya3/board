def test_mcp_v2_imports():
    from mcp import Client  # noqa: F401
    from mcp.server import MCPServer  # noqa: F401
    from mcp.server.mcpserver.exceptions import ToolError  # noqa: F401
    from mcp.types import ToolAnnotations  # noqa: F401

    import board  # noqa: F401

import asyncio
import logging
import os
import sys
from typing import Any, Dict, List

from mcp.server.fastmcp.server import FastMCP
from mcp.server.fastmcp.tools import ToolManager

from mcp_shell_server.shell_executor import ShellExecutor

if sys.platform != "win32":
    import pwd


class MCPShellServer:
    """A server that executes shell commands."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        allow_commands: List[str] = None,
    ):
        self.host = host
        self.port = port
        self.allow_commands = allow_commands or []
        self._server = None
        self._tool_manager = ToolManager()
        self.shell_executor = ShellExecutor(allow_commands=self.allow_commands)

        # Register tools
        self._tool_manager.register(list_tools)
        self._tool_manager.register(call_tool)

    async def start(self):
        """Start the server."""
        self._server = FastMCP(
            tool_manager=self._tool_manager,
            host=self.host,
            port=self.port,
            title="MCP Shell Server",
        )
        # Pass the server instance to the tools
        list_tools.server = self
        call_tool.server = self
        await self._server.run_streamable_http_async()

    def stop(self):
        """Stop the server."""
        if self._server and self._server.should_exit:
            self._server.should_exit = True


async def list_tools(server: MCPShellServer) -> Dict[str, Any]:
    """List available tools."""
    return {"tools": server._tool_manager.get_tools()}


async def call_tool(
    server: MCPShellServer, name: str, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """Call a tool."""
    if name == "shell_execute":
        return await server.shell_executor.execute(**arguments)
    else:
        raise ValueError(f"Tool not found: {name}")


def main():
    """Main entry point."""
    logging.basicConfig(level=logging.INFO)
    allow_commands_str = os.environ.get("ALLOW_COMMANDS", "")
    allow_commands = [cmd.strip() for cmd in allow_commands_str.split(",") if cmd.strip()]
    server = MCPShellServer(allow_commands=allow_commands)
    asyncio.run(server.start())


if __name__ == "__main__":
    main()

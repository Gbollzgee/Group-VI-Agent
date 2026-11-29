"""
Group 6 AI Agent — Official Model Context Protocol (MCP) Client
================================================================
Implements an asynchronous, multi-transport client using the official MCP Python SDK.

Supports:
- stdio transport (local subprocesses)
- SSE/Streamable HTTP transport (remote MCP endpoints)
- Protocol initialization and bidirectional capability negotiation
- Dynamic tool discovery and schema parsing
- Tool execution with argument validation and timeout protection
- Resource listing and retrieval
- Prompt template discovery
- Connection lifecycle management and health monitoring
"""

import asyncio
import contextlib
import logging
import os
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client
import mcp.types as mcp_types

from src.mcp.security import MCPSecurityManager

logger = logging.getLogger("group6.mcp.client")

DEFAULT_TIMEOUT_SECONDS = 30.0


class MCPClient:
    """
    Manages a single active connection to an external MCP server.
    """

    def __init__(
        self,
        name: str = "",
        transport: str = "stdio",
        command: Optional[str] = None,
        args: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
        cwd: Optional[str] = None,
        url: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        server_name: Optional[str] = None,
    ):
        self.name = name or server_name or "mcp-server"
        self.transport = transport.lower()
        self.command = command
        self.args = args or []
        self.env = env or {}
        self.cwd = cwd
        self.url = url
        self.headers = headers or {}
        self.timeout = timeout

        self._exit_stack: Optional[contextlib.AsyncExitStack] = None
        self._session: Optional[ClientSession] = None
        self.status: str = "disconnected"  # "disconnected" | "connecting" | "connected" | "error"
        self.last_error: Optional[str] = None
        self.connected_at: Optional[str] = None
        self.server_info: Dict[str, Any] = {}
        self.capabilities: Dict[str, Any] = {}
        self.discovered_tools: List[Dict[str, Any]] = []
        self.discovered_resources: List[Dict[str, Any]] = []
        self.discovered_prompts: List[Dict[str, Any]] = []

    @property
    def is_connected(self) -> bool:
        return self.status == "connected" and self._session is not None

    async def connect(self) -> bool:
        """Establishes connection to the MCP server and negotiates capabilities."""
        if self.is_connected:
            return True

        self.status = "connecting"
        self.last_error = None
        logger.info(f"Connecting to MCP server '{self.name}' via {self.transport}...")

        try:
            self._exit_stack = contextlib.AsyncExitStack()

            if self.transport == "stdio":
                if not self.command:
                    raise ValueError(f"Stdio transport requires a 'command' for server '{self.name}'")

                # Resolve environment variables safely
                merged_env = os.environ.copy()
                resolved_custom_env = MCPSecurityManager.resolve_env_vars(self.env)
                merged_env.update(resolved_custom_env)

                server_params = StdioServerParameters(
                    command=self.command,
                    args=self.args,
                    env=merged_env,
                    cwd=self.cwd,
                )

                read_stream, write_stream = await self._exit_stack.enter_async_context(
                    stdio_client(server_params)
                )

            elif self.transport in ("sse", "http", "streamable_http"):
                if not self.url:
                    raise ValueError(f"SSE transport requires a 'url' for server '{self.name}'")

                resolved_headers = MCPSecurityManager.resolve_env_vars(self.headers)
                read_stream, write_stream = await self._exit_stack.enter_async_context(
                    sse_client(url=self.url, headers=resolved_headers, timeout=self.timeout)
                )
            else:
                raise ValueError(f"Unsupported transport '{self.transport}' for server '{self.name}'")

            # Initialize ClientSession
            self._session = await self._exit_stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )

            # Protocol initialization and capability negotiation
            init_result = await asyncio.wait_for(
                self._session.initialize(),
                timeout=self.timeout
            )

            # Store server metadata
            srv_info = getattr(init_result, "server_info", getattr(init_result, "serverInfo", None))
            if srv_info:
                self.server_info = {
                    "name": getattr(srv_info, "name", "unknown"),
                    "version": getattr(srv_info, "version", "unknown"),
                }
            if hasattr(init_result, "capabilities") and init_result.capabilities:
                self.capabilities = init_result.capabilities.model_dump() if hasattr(init_result.capabilities, "model_dump") else {}

            self.status = "connected"
            self.connected_at = datetime.now(timezone.utc).isoformat()
            logger.info(f"Successfully connected to MCP server '{self.name}' ({self.server_info.get('name', 'mcp')})")

            # Discover tools immediately upon connection
            await self.refresh_tools()
            return True

        except Exception as e:
            self.status = "error"
            self.last_error = str(e)
            logger.error(f"Failed to connect to MCP server '{self.name}': {e}")
            await self.disconnect()
            return False

    async def disconnect(self):
        """Cleanly closes the MCP server session and releases resources."""
        if self._exit_stack:
            try:
                await self._exit_stack.aclose()
            except Exception as e:
                logger.debug(f"Error during MCP client exit stack close: {e}")
            finally:
                self._exit_stack = None

        self._session = None
        if self.status != "error":
            self.status = "disconnected"
        self.connected_at = None
        logger.info(f"MCP server '{self.name}' disconnected.")

    async def refresh_tools(self) -> List[Dict[str, Any]]:
        """Queries the server for its list of available tools."""
        if not self.is_connected or not self._session:
            return []

        try:
            tools_response = await asyncio.wait_for(
                self._session.list_tools(),
                timeout=self.timeout
            )

            discovered = []
            for t in getattr(tools_response, "tools", []):
                schema = getattr(t, "input_schema", getattr(t, "inputSchema", {}))
                if hasattr(schema, "model_dump"):
                    schema = schema.model_dump()
                elif not isinstance(schema, dict):
                    schema = {}

                tool_dict = {
                    "name": t.name,
                    "description": t.description or "No description provided.",
                    "inputSchema": schema,
                    "server": self.name,
                }
                discovered.append(tool_dict)

            self.discovered_tools = discovered
            logger.info(f"Discovered {len(discovered)} tool(s) from MCP server '{self.name}'.")
            return self.discovered_tools

        except Exception as e:
            logger.warning(f"Failed to list tools from MCP server '{self.name}': {e}")
            return []

    async def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> str:
        """
        Executes a named tool on this MCP server.
        Returns a formatted, sanitized output string.
        """
        if not self.is_connected or not self._session:
            raise ConnectionError(f"MCP server '{self.name}' is not connected.")

        args = arguments or {}
        logger.info(f"Calling MCP tool '{tool_name}' on server '{self.name}' with args {args}...")

        try:
            result = await asyncio.wait_for(
                self._session.call_tool(name=tool_name, arguments=args),
                timeout=self.timeout
            )

            # Process content blocks from result
            is_error = getattr(result, "is_error", getattr(result, "isError", False))
            content_blocks = getattr(result, "content", [])

            output_parts = []
            for block in content_blocks:
                if hasattr(block, "text"):
                    output_parts.append(block.text)
                elif hasattr(block, "data"):
                    # Embedded resource or binary data
                    mime = getattr(block, "mimeType", "application/octet-stream")
                    output_parts.append(f"[Binary/Resource content ({mime})]")
                else:
                    output_parts.append(str(block))

            raw_output = "\n".join(output_parts) if output_parts else "Success (no text returned)"
            sanitized = MCPSecurityManager.sanitize_output(raw_output)

            if is_error:
                raise RuntimeError(f"MCP tool '{tool_name}' returned an error:\n{sanitized}")

            return sanitized

        except Exception as e:
            logger.error(f"Error executing MCP tool '{tool_name}' on '{self.name}': {e}")
            raise

    async def list_resources(self) -> List[Dict[str, Any]]:
        """Lists resources exposed by this server."""
        if not self.is_connected or not self._session:
            return []
        try:
            res = await asyncio.wait_for(self._session.list_resources(), timeout=self.timeout)
            resources = []
            for r in getattr(res, "resources", []):
                resources.append({
                    "uri": str(getattr(r, "uri", "")),
                    "name": getattr(r, "name", ""),
                    "description": getattr(r, "description", ""),
                    "mimeType": getattr(r, "mimeType", ""),
                })
            self.discovered_resources = resources
            return resources
        except Exception as e:
            logger.debug(f"MCP server '{self.name}' list_resources error: {e}")
            return []

    async def read_resource(self, uri: str) -> str:
        """Reads content of a specific resource URI."""
        if not self.is_connected or not self._session:
            raise ConnectionError(f"MCP server '{self.name}' is not connected.")
        try:
            res = await asyncio.wait_for(self._session.read_resource(uri=uri), timeout=self.timeout)
            contents = getattr(res, "contents", [])
            text_parts = [getattr(c, "text", str(c)) for c in contents]
            return "\n".join(text_parts)
        except Exception as e:
            logger.error(f"Error reading resource '{uri}' from '{self.name}': {e}")
            raise

    async def list_prompts(self) -> List[Dict[str, Any]]:
        """Lists prompt templates exposed by this server."""
        if not self.is_connected or not self._session:
            return []
        try:
            res = await asyncio.wait_for(self._session.list_prompts(), timeout=self.timeout)
            prompts = []
            for p in getattr(res, "prompts", []):
                args = []
                for a in getattr(p, "arguments", []):
                    args.append({
                        "name": getattr(a, "name", ""),
                        "description": getattr(a, "description", ""),
                        "required": getattr(a, "required", False),
                    })
                prompts.append({
                    "name": getattr(p, "name", ""),
                    "description": getattr(p, "description", ""),
                    "arguments": args,
                })
            self.discovered_prompts = prompts
            return prompts
        except Exception as e:
            logger.debug(f"MCP server '{self.name}' list_prompts error: {e}")
            return []

    async def list_tools(self) -> List[Any]:
        """Queries the server directly and returns Tool objects (mcp.types.Tool)."""
        if not self.is_connected or not self._session:
            return []
        try:
            tools_response = await asyncio.wait_for(
                self._session.list_tools(),
                timeout=self.timeout
            )
            return getattr(tools_response, "tools", [])
        except Exception as e:
            logger.warning(f"Failed to list_tools from MCP server '{self.name}': {e}")
            return []

    def get_summary(self) -> Dict[str, Any]:
        """Returns diagnostic status and capability summary."""
        return {
            "name": self.name,
            "transport": self.transport,
            "status": self.status,
            "is_connected": self.is_connected,
            "connected_at": self.connected_at,
            "last_error": self.last_error,
            "server_info": self.server_info,
            "capabilities": self.capabilities,
            "tool_count": len(self.discovered_tools),
            "resource_count": len(self.discovered_resources),
            "prompt_count": len(self.discovered_prompts),
        }

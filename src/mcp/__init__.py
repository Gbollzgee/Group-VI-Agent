"""
Group 6 AI Agent — Model Context Protocol (MCP) Package
========================================================
Exports:
- MCPClient: Connection management, capability negotiation, tool/resource/prompt discovery
- MCPServerManager: Multi-server configuration, connection orchestration
- MCPTool: Unified tool adapter inheriting from src.tools.Tool
- MCPSecurityManager: Security permissions, authorization checks, secret scrubbing
- mcp_manager: Global singleton instance
"""

from src.mcp.client import MCPClient
from src.mcp.manager import MCPServerManager, mcp_manager
from src.mcp.tool import MCPTool
from src.mcp.security import MCPSecurityManager

__all__ = [
    "MCPClient",
    "MCPServerManager",
    "mcp_manager",
    "MCPTool",
    "MCPSecurityManager",
]

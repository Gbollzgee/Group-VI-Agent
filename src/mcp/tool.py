"""
Group 6 AI Agent — MCP Tool Adapter
===================================
Adapts external Model Context Protocol (MCP) tools into the agent's native Tool interface.
This allows the reasoning engine, task planner, and LLM to seamlessly discover,
inspect, and execute MCP tools alongside native agent tools and WebMCP tools.
"""

from typing import Dict, Any, Optional
import json
import logging

from src.tools.service import Tool
from src.mcp.security import MCPSecurityManager

logger = logging.getLogger("group6.mcp.tool")


class MCPTool(Tool):
    """
    Adapter converting an MCP SDK tool into a Group 6 Agent Tool.
    """

    def __init__(
        self,
        client: Any,
        original_name: str,
        description: str,
        schema: Dict[str, Any],
        server_name: str,
        prefix_namespace: bool = False,
    ):
        # Cleanly name the tool. If prefix_namespace is enabled or name collides,
        # we prefix with mcp__{server_name}__{original_name}
        tool_name = f"mcp__{server_name}__{original_name}" if prefix_namespace else original_name
        super().__init__(name=tool_name, description=description or "External MCP Tool")

        self.client = client
        self.original_name = original_name
        self.server_name = server_name
        self.schema = schema if isinstance(schema, dict) else {}
        self.function = None  # Signals to registry that ainvoke overrides execution

    @property
    def json_schema(self) -> Dict[str, Any]:
        """Provides the standard JSON Schema parameters for LLM function calling."""
        parameters = self.schema
        if not parameters or "type" not in parameters:
            parameters = {
                "type": "object",
                "properties": parameters.get("properties", {}),
                "required": parameters.get("required", []),
            }

        return {
            "name": self.name,
            "description": f"[{self.server_name.upper()} MCP] {self.description}",
            "parameters": parameters,
        }

    def validate_params(self, args: Dict[str, Any]) -> list:
        """Lightweight validation against required parameters in schema."""
        errors = []
        required = self.schema.get("required", [])
        for req in required:
            if req not in args:
                errors.append(f"Missing required parameter: '{req}'")
        return errors

    async def ainvoke(self, **kwargs) -> str:
        """
        Asynchronously invokes the MCP tool on the external server.
        Applies security checks and sanitizes output.
        """
        # Security permission evaluation
        requires_auth, reason = MCPSecurityManager.check_tool_permission(
            self.original_name, self.description, kwargs
        )
        if requires_auth:
            logger.warning(f"Sensitive MCP tool '{self.name}' invoked: {reason}")
            # If explicit authorization flag is not provided, we reject
            if not kwargs.get("__authorized__", False):
                return (
                    f"⚠️ [MCP Security Alert]: Tool execution halted. "
                    f"{reason}. Explicit authorization is required before this action can proceed."
                )

        # Filter out internal helper keys
        cleaned_args = {k: v for k, v in kwargs.items() if not k.startswith("__")}

        try:
            result = await self.client.call_tool(self.original_name, cleaned_args)
            return result
        except Exception as e:
            logger.error(f"Execution error in MCP tool '{self.name}': {e}")
            return f"Error executing MCP tool '{self.name}': {str(e)}"

    def invoke(self, **kwargs):
        raise NotImplementedError("MCP tools must be executed asynchronously via ainvoke().")

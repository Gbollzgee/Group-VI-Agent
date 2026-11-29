"""
Group 6 AI Agent — MCP Server Manager
======================================
Coordinates multi-server MCP connections, persistent configurations,
dynamic tool discovery, and integration with the agent's central tool registry.
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, Any, List, Optional
import asyncio

from src.mcp.client import MCPClient
from src.mcp.tool import MCPTool
from src.mcp.security import MCPSecurityManager

logger = logging.getLogger("group6.mcp.manager")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "mcp_servers.json"


class MCPServerManager:
    """
    Manages multiple external Model Context Protocol (MCP) servers.
    """

    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.servers_config: Dict[str, Dict[str, Any]] = {}
        self.clients: Dict[str, MCPClient] = {}
        self._lock = asyncio.Lock()
        self.load_config()

    def load_config(self):
        """Loads MCP server configurations from JSON file."""
        if self.config_path.exists():
            try:
                data = json.loads(self.config_path.read_text(encoding="utf-8"))
                # Support both standard {"mcpServers": {...}} format and direct {"servers": {...}}
                self.servers_config = data.get("mcpServers", data.get("servers", data))
                logger.info(f"Loaded {len(self.servers_config)} MCP server configuration(s) from {self.config_path.name}")
            except Exception as e:
                logger.error(f"Error loading MCP config from {self.config_path}: {e}")
                self.servers_config = {}
        else:
            # Provide initial template configuration
            self.servers_config = {}
            self.save_config()

    def save_config(self):
        """Persists MCP server configurations to JSON file."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            output_data = {"mcpServers": self.servers_config}
            self.config_path.write_text(json.dumps(output_data, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error(f"Error saving MCP config to {self.config_path}: {e}")

    def add_server(
        self,
        name: str,
        transport: str = "stdio",
        command: Optional[str] = None,
        args: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
        cwd: Optional[str] = None,
        url: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
        enabled: bool = True,
        auto_connect: bool = False,
    ) -> Dict[str, Any]:
        """Adds or updates an MCP server configuration."""
        server_entry = {
            "name": name,
            "transport": transport.lower(),
            "enabled": enabled,
            "command": command,
            "args": args or [],
            "env": env or {},
            "cwd": cwd,
            "url": url,
            "headers": headers or {},
            "auto_connect": auto_connect,
        }
        self.servers_config[name] = server_entry
        self.save_config()
        logger.info(f"Added/Updated MCP server configuration for '{name}'")
        return server_entry

    def remove_server(self, name: str) -> bool:
        """Removes an MCP server configuration and disconnects if active."""
        if name in self.servers_config:
            if name in self.clients:
                asyncio.create_task(self.clients[name].disconnect())
                del self.clients[name]
            del self.servers_config[name]
            self.save_config()
            logger.info(f"Removed MCP server '{name}'")
            return True
        return False

    def toggle_server(self, name: str, enabled: bool) -> bool:
        """Enables or disables an MCP server."""
        if name in self.servers_config:
            self.servers_config[name]["enabled"] = enabled
            self.save_config()
            if not enabled and name in self.clients:
                asyncio.create_task(self.clients[name].disconnect())
            return True
        return False

    def get_client(self, name: str) -> Optional[MCPClient]:
        """Returns the MCPClient instance for a configured server, creating it if needed."""
        if name not in self.servers_config:
            return None

        if name not in self.clients:
            cfg = self.servers_config[name]
            client = MCPClient(
                name=name,
                transport=cfg.get("transport", "stdio"),
                command=cfg.get("command"),
                args=cfg.get("args", []),
                env=cfg.get("env", {}),
                cwd=cfg.get("cwd"),
                url=cfg.get("url"),
                headers=cfg.get("headers", {}),
            )
            self.clients[name] = client

        return self.clients[name]

    async def connect_server(self, name: str) -> bool:
        """Connects to a specific named MCP server."""
        client = self.get_client(name)
        if not client:
            logger.error(f"Cannot connect: MCP server '{name}' is not configured.")
            return False
        return await client.connect()

    async def disconnect_server(self, name: str):
        """Disconnects a specific MCP server."""
        if name in self.clients:
            await self.clients[name].disconnect()

    async def connect_all_enabled(self) -> Dict[str, bool]:
        """Connects concurrently to all enabled MCP servers marked for auto_connect or active use."""
        results = {}
        connect_tasks = []
        server_names = []

        for name, cfg in self.servers_config.items():
            if cfg.get("enabled", True):
                client = self.get_client(name)
                if client and not client.is_connected:
                    connect_tasks.append(client.connect())
                    server_names.append(name)

        if connect_tasks:
            outcomes = await asyncio.gather(*connect_tasks, return_exceptions=True)
            for name, outcome in zip(server_names, outcomes):
                results[name] = bool(outcome) if not isinstance(outcome, Exception) else False

        return results

    async def disconnect_all(self):
        """Cleanly disconnects all active MCP clients."""
        tasks = [client.disconnect() for client in self.clients.values()]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def get_all_tools(self) -> List[MCPTool]:
        """
        Gathers all discovered tools across all currently connected MCP servers,
        wrapping each tool in an MCPTool instance ready for registration in Agent.Registry.
        """
        all_tools = []
        for name, client in self.clients.items():
            if client.is_connected:
                for tool_dict in client.discovered_tools:
                    tool_instance = MCPTool(
                        client=client,
                        original_name=tool_dict["name"],
                        description=tool_dict["description"],
                        schema=tool_dict["inputSchema"],
                        server_name=name,
                        prefix_namespace=False,  # Can enable prefix if duplicate names occur
                    )
                    all_tools.append(tool_instance)
        return all_tools

    def get_status_overview(self) -> Dict[str, Any]:
        """Returns a high-level status summary of all configured MCP servers as a dict keyed by name."""
        servers_map: Dict[str, Any] = {}
        for name, cfg in self.servers_config.items():
            client = self.clients.get(name)
            is_connected = client.is_connected if client else False
            discovered = client.discovered_tools if client else []
            status = client.status if client else ("enabled" if cfg.get("enabled", True) else "disabled")
            last_error = client.last_error if client else None

            # Safe sanitized configuration preview without exposing tokens
            safe_cfg = MCPSecurityManager.scrub_dict_secrets(dict(cfg))

            servers_map[name] = {
                "name": name,
                "transport": cfg.get("transport", "stdio"),
                "enabled": cfg.get("enabled", True),
                "is_connected": is_connected,
                "status": status,
                "tool_count": len(discovered),
                "tools": [{"name": t["name"], "description": t.get("description", "")} for t in discovered],
                "resources": [],
                "last_error": str(last_error) if last_error else None,
                "config": safe_cfg,
            }
        return {
            "servers": servers_map,
            "total_servers": len(servers_map),
            "connected_count": sum(1 for s in servers_map.values() if s["is_connected"]),
        }


# Global singleton instance for system-wide access
mcp_manager = MCPServerManager()

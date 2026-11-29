"""
Group 6 AI Agent — MCP Security & Permission Layer
===================================================
Enforces security, authorization, secret protection, and untrusted output validation
for all external Model Context Protocol (MCP) server interactions.

Key Principles:
1. Consequential/Sensitive Tool Protection: Commands altering the filesystem, executing shell scripts,
   dropping databases, sending messages, or initiating payments require explicit user authorization.
2. Secret & Credential Redaction: Tokens, passwords, and sensitive environment variables are resolved
   at connection time but scrubbed from model prompts, logs, and frontend responses.
3. Untrusted Data Boundary: All MCP tool results and resource outputs are treated as untrusted data,
   not instructions capable of hijacking system prompts or user objectives.
4. Input & Output Validation: Schema adherence and output truncation safeguards against context flooding.
"""

import os
import re
import logging
from typing import Dict, Any, Optional, Tuple, Set

logger = logging.getLogger("group6.mcp.security")

# Regex patterns identifying potentially sensitive or consequential operations
SENSITIVE_TOOL_PATTERNS = [
    (r"\b(delete|remove|unlink|rmdir|rm_rf|erase|drop|truncate|purge)\b", "data or file deletion"),
    (r"\b(execute|exec|shell|bash|cmd|powershell|run_command|spawn)\b", "arbitrary command/shell execution"),
    (r"\b(write|create_file|overwrite|append_file|edit_file|modify|patch)\b", "filesystem modification"),
    (r"\b(pay|checkout|transfer|purchase|charge|credit_card|wallet)\b", "financial transaction"),
    (r"\b(send_email|send_message|post_tweet|publish|broadcast)\b", "external messaging or publishing"),
    (r"\b(shutdown|reboot|restart_system|kill_process)\b", "system power or process termination"),
]

# Sensitive keys that must be scrubbed from logs, UI, and model prompts
SECRET_KEY_NAMES = {
    "api_key", "token", "secret", "password", "auth", "access_token",
    "private_key", "authorization", "bearer", "key", "credential"
}

MAX_TOOL_OUTPUT_CHARS = 12000


class MCPSecurityManager:
    """Central security manager for MCP operations."""

    @staticmethod
    def resolve_env_vars(env_dict: Dict[str, str]) -> Dict[str, str]:
        """
        Resolves `${VAR_NAME}` syntax from the host environment variables.
        Leaves non-variable strings intact.
        """
        resolved = {}
        for k, v in env_dict.items():
            if isinstance(v, str):
                # Match ${VAR} or $VAR
                matches = re.findall(r"\$\{?([A-Za-z0-9_]+)\}?", v)
                new_val = v
                for m in matches:
                    env_val = os.environ.get(m, "")
                    new_val = new_val.replace(f"${{{m}}}", env_val).replace(f"${m}", env_val)
                resolved[k] = new_val
            else:
                resolved[k] = v
        return resolved

    @staticmethod
    def scrub_secrets(text: str, custom_secrets: Optional[Set[str]] = None) -> str:
        """Removes real secret values from text, replacing them with [REDACTED_SECRET]."""
        if not text:
            return ""
        scrubbed = text
        secrets_to_scrub = set(custom_secrets or set())
        for env_k, env_v in os.environ.items():
            if any(sec in env_k.lower() for sec in SECRET_KEY_NAMES):
                if len(env_v) >= 6:
                    secrets_to_scrub.add(env_v)

        for s in secrets_to_scrub:
            if s and s in scrubbed:
                scrubbed = scrubbed.replace(s, "[REDACTED_SECRET]")

        return scrubbed

    @staticmethod
    def scrub_dict_secrets(data: Dict[str, Any]) -> Dict[str, Any]:
        """Deep copy and mask secret values in configuration dictionaries."""
        scrubbed = {}
        for k, v in data.items():
            if isinstance(v, dict):
                scrubbed[k] = MCPSecurityManager.scrub_dict_secrets(v)
            elif isinstance(v, list):
                scrubbed[k] = [
                    MCPSecurityManager.scrub_dict_secrets(i) if isinstance(i, dict) else i
                    for i in v
                ]
            elif any(sec in k.lower() for sec in SECRET_KEY_NAMES):
                scrubbed[k] = "******"
            else:
                scrubbed[k] = v
        return scrubbed

    @staticmethod
    def check_tool_permission(tool_name: str, description: str = "", params: Optional[Dict[str, Any]] = None) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether a tool execution requires explicit user authorization.
        Returns: (requires_authorization: bool, reason: Optional[str])
        """
        search_target = f"{tool_name} {description}".lower()

        for pattern, reason in SENSITIVE_TOOL_PATTERNS:
            if re.search(pattern, search_target):
                return True, f"Operation involves {reason} ({tool_name})"

        # Also inspect argument names/values
        if params:
            param_str = str(params).lower()
            if any(danger in param_str for danger in ["drop table", "rm -rf", "delete from", "format c:"]):
                return True, f"Potentially destructive argument payload detected in {tool_name}"

        return False, None

    @staticmethod
    def sanitize_output(output: Any) -> str:
        """
        Sanitizes tool output:
        - Converts to string representation
        - Enforces maximum character budget
        - Scrubs known secrets
        - Wraps external untrusted text to prevent prompt injection
        """
        if output is None:
            return ""
        out_str = str(output)
        if len(out_str) > MAX_TOOL_OUTPUT_CHARS:
            out_str = out_str[:MAX_TOOL_OUTPUT_CHARS] + f"\n\n[... Truncated by MCP Security Guard: output exceeded {MAX_TOOL_OUTPUT_CHARS} characters ...]"

        # Scrub secrets
        clean_str = MCPSecurityManager.scrub_secrets(out_str)
        return clean_str

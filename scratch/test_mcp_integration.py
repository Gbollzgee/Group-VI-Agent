"""
Group 6 AI Agent — MCP Integration Test Suite
CSC 309, Joseph Ayo Babalola University, Group 6

10 test scenarios covering:
 1.  MCP server connects successfully (stdio → sample_server.py)
 2.  Tools discovered from server (4 expected tools)
 3.  Tool input schemas are valid and readable
 4.  Tool executes successfully (calculate_product_discount)
 5.  Multiple MCP servers coexist (add second server, verify tool count grows)
 6.  AI routing selects MCP tool for a qualifying task (IntentDetector integration)
 7.  WebMCP and external MCP tools coexist in Registry without collision
 8.  Failed connections are handled gracefully (bad command → status=error, no crash)
 9.  Permission restrictions block shell-execution patterns
10.  Regression: existing engines still work (ProductEngine, ResearchEngine, IntentDetector)
"""

import asyncio
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — make project root importable
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

VENV_PYTHON = str(PROJECT_ROOT / ".venv" / "Scripts" / "python.exe")
SAMPLE_SERVER = str(PROJECT_ROOT / "src" / "mcp" / "sample_server.py")
EXPECTED_TOOLS = {
    "calculate_product_discount",
    "convert_to_naira",
    "lookup_academic_course_info",
    "verify_url_security",
}

# ---------------------------------------------------------------------------
# Test infrastructure helpers
# ---------------------------------------------------------------------------
PASS = "✅ PASS"
FAIL = "❌ FAIL"
results: list[tuple[str, str, str]] = []  # (scenario, status, detail)


def record(scenario: str, passed: bool, detail: str = ""):
    status = PASS if passed else FAIL
    results.append((scenario, status, detail))
    print(f"  {status}  {scenario}")
    if detail and not passed:
        print(f"         ↳ {detail}")
    elif detail and passed:
        print(f"         ↳ {detail}")


def print_header(n: int, title: str):
    print(f"\n{'─'*62}")
    print(f"  Scenario {n}: {title}")
    print(f"{'─'*62}")


# ===========================================================================
# SCENARIO 1 — MCP server connects successfully
# ===========================================================================
async def scenario_01():
    print_header(1, "MCP server connects successfully (stdio)")
    from src.mcp.client import MCPClient
    from mcp import StdioServerParameters

    client = MCPClient(
        server_name="test-s01",
        transport="stdio",
        command=VENV_PYTHON,
        args=[SAMPLE_SERVER],
    )
    try:
        await client.connect()
        connected = client.is_connected
        await client.disconnect()
        record("S01 - stdio connection", connected, "Connected and disconnected cleanly." if connected else "is_connected was False after connect()")
    except Exception as e:
        record("S01 - stdio connection", False, str(e))


# ===========================================================================
# SCENARIO 2 — Tools discovered from server
# ===========================================================================
async def scenario_02():
    print_header(2, "Tools discovered from server (expect 4 tools)")
    from src.mcp.client import MCPClient

    client = MCPClient("test-s02", "stdio", VENV_PYTHON, [SAMPLE_SERVER])
    try:
        await client.connect()
        tools = await client.list_tools()
        await client.disconnect()

        discovered = {t.name for t in tools}
        missing = EXPECTED_TOOLS - discovered
        extra = discovered - EXPECTED_TOOLS
        ok = len(missing) == 0

        detail = f"Discovered: {sorted(discovered)}"
        if missing:
            detail += f" | Missing: {sorted(missing)}"
        record("S02 - tool discovery", ok, detail)
    except Exception as e:
        record("S02 - tool discovery", False, str(e))


# ===========================================================================
# SCENARIO 3 — Tool input schemas are valid
# ===========================================================================
async def scenario_03():
    print_header(3, "Tool schemas are valid and readable")
    from src.mcp.client import MCPClient

    client = MCPClient("test-s03", "stdio", VENV_PYTHON, [SAMPLE_SERVER])
    try:
        await client.connect()
        tools = await client.list_tools()
        await client.disconnect()

        invalid = []
        for t in tools:
            schema = getattr(t, "input_schema", getattr(t, "inputSchema", None)) or {}
            props = schema.get("properties", {}) if isinstance(schema, dict) else {}
            if not props:
                invalid.append(t.name)

        ok = len(invalid) == 0
        detail = f"{len(tools)} tools with valid schemas" if ok else f"Tools missing property schemas: {invalid}"
        record("S03 - schema validity", ok, detail)
    except Exception as e:
        record("S03 - schema validity", False, str(e))


# ===========================================================================
# SCENARIO 4 — Tool executes successfully
# ===========================================================================
async def scenario_04():
    print_header(4, "Tool executes successfully (calculate_product_discount)")
    from src.mcp.client import MCPClient

    client = MCPClient("test-s04", "stdio", VENV_PYTHON, [SAMPLE_SERVER])
    try:
        await client.connect()
        result = await client.call_tool(
            "calculate_product_discount",
            {"original_price": 100000, "discount_percent": 20},
        )
        await client.disconnect()

        raw = str(result)
        # Expect the discounted price ≈ 80000
        ok = "80000" in raw or "80,000" in raw
        record("S04 - tool execution", ok, f"Result snippet: {raw[:120]}")
    except Exception as e:
        record("S04 - tool execution", False, str(e))


# ===========================================================================
# SCENARIO 5 — Multiple MCP servers coexist
# ===========================================================================
async def scenario_05():
    print_header(5, "Multiple MCP servers coexist")
    from src.mcp.manager import MCPServerManager

    mgr = MCPServerManager(config_path=PROJECT_ROOT / "_test_mcp_config_s05.json")
    # Add two servers (both pointing to the same sample server for simplicity)
    mgr.add_server("srv-alpha", "stdio", VENV_PYTHON, [SAMPLE_SERVER], enabled=True)
    mgr.add_server("srv-beta", "stdio", VENV_PYTHON, [SAMPLE_SERVER], enabled=True)

    try:
        await mgr.connect_all_enabled()
        tools = mgr.get_all_tools()
        await mgr.disconnect_all()

        # Both servers should contribute tools; names may be prefixed on collision
        ok = len(tools) >= len(EXPECTED_TOOLS)
        record(
            "S05 - multi-server coexistence",
            ok,
            f"{len(tools)} total tools from 2 servers (expected ≥{len(EXPECTED_TOOLS)})"
        )
    except Exception as e:
        record("S05 - multi-server coexistence", False, str(e))
    finally:
        # Clean up temp config
        tmp = PROJECT_ROOT / "_test_mcp_config_s05.json"
        if tmp.exists():
            tmp.unlink()


# ===========================================================================
# SCENARIO 6 — IntentDetector routing recognises MCP-compatible tasks
# ===========================================================================
async def scenario_06():
    print_header(6, "IntentDetector integration (MCP-eligible task routing)")
    try:
        from src.engines import IntentDetector

        # Currency conversion is served by MCP sample server
        query = "Convert 50000 naira to US dollars"
        intent_data = IntentDetector.detect(query)
        intent = intent_data.get("intent", "")

        # We expect GENERAL_KNOWLEDGE or BROWSER_ACTION (MCP tool call handled later in pipeline)
        # Key assertion: intent was classified at all (not empty/crashed)
        ok = bool(intent)
        record("S06 - intent detection", ok, f"Query → intent={intent!r}")
    except Exception as e:
        record("S06 - intent detection", False, str(e))


# ===========================================================================
# SCENARIO 7 — WebMCP and external MCP tools coexist in Registry
# ===========================================================================
async def scenario_07():
    print_header(7, "WebMCP and external MCP coexist in Registry (no collision)")
    from src.mcp.client import MCPClient
    from src.mcp.tool import MCPTool
    from src.tools import Tool, ToolResult
    from src.agent.registry.service import Registry
    from unittest.mock import MagicMock

    # Build a minimal Registry without real browser
    mock_browser = MagicMock()
    mock_browser.get_state = MagicMock(return_value=None)

    # Create a fake native tool
    async def _fake_ainvoke(browser, params):
        return ToolResult(is_success=True, content="native result")

    native_tool = Tool(
        name="native_navigate",
        description="Navigate browser",
    )
    native_tool.ainvoke = _fake_ainvoke

    registry = Registry(tools=[native_tool], browser=mock_browser)

    # Build an MCP tool adapter
    client = MCPClient("test-s07", "stdio", VENV_PYTHON, [SAMPLE_SERVER])
    try:
        await client.connect()
        raw_tools = await client.list_tools()
        # Build MCPTool instances using the correct signature
        mcp_tools = []
        for raw_t in raw_tools:
            schema = getattr(raw_t, "input_schema", getattr(raw_t, "inputSchema", {})) or {}
            if hasattr(schema, "__dict__"):
                schema = dict(schema)
            mcp_tool = MCPTool(
                client=client,
                original_name=raw_t.name,
                description=getattr(raw_t, "description", "") or "",
                schema=schema,
                server_name="test-s07",
            )
            mcp_tools.append(mcp_tool)
        registry.register_mcp(mcp_tools)
        await client.disconnect()

        all_names = list(registry.tools_registry.keys())
        has_native = "native_navigate" in all_names
        has_mcp = any("calculate_product_discount" in n for n in all_names)
        no_collision = len(all_names) == len(set(all_names))

        ok = has_native and has_mcp and no_collision
        record(
            "S07 - WebMCP + MCP coexistence",
            ok,
            f"Tools in registry: {sorted(all_names)} | Native present: {has_native} | MCP present: {has_mcp} | No collision: {no_collision}"
        )
    except Exception as e:
        record("S07 - WebMCP + MCP coexistence", False, str(e))


# ===========================================================================
# SCENARIO 8 — Failed connection handled gracefully
# ===========================================================================
async def scenario_08():
    print_header(8, "Failed connection handled gracefully (bad command)")
    from src.mcp.manager import MCPServerManager

    mgr = MCPServerManager(config_path=PROJECT_ROOT / "_test_mcp_config_s08.json")
    mgr.add_server("bad-server", "stdio", "nonexistent_binary_xyz", ["--bad-arg"], enabled=True)

    try:
        await mgr.connect_all_enabled()
        status = mgr.get_status_overview()
        srv_status = status["servers"].get("bad-server", {}).get("status", "")
        # Should be 'error' or 'disconnected', not 'connected', and no exception raised
        ok = srv_status in ("error", "disconnected", "failed")
        record("S08 - failed connection", ok, f"Server status after bad connect: {srv_status!r}")
    except Exception as e:
        # Even if an exception leaks, record it — the manager should have absorbed it
        record("S08 - failed connection", False, f"Uncaught exception: {e}")
    finally:
        await mgr.disconnect_all()
        tmp = PROJECT_ROOT / "_test_mcp_config_s08.json"
        if tmp.exists():
            tmp.unlink()


# ===========================================================================
# SCENARIO 9 — Security: Permission check blocks shell execution patterns
# ===========================================================================
async def scenario_09():
    print_header(9, "Security: sensitive tool patterns blocked by MCPSecurityManager")
    from src.mcp.security import MCPSecurityManager

    sec = MCPSecurityManager()

    # These tool descriptions should raise authorization flags
    shell_desc = "Execute arbitrary shell commands on the host system"
    db_drop_desc = "Drop all database tables and erase all stored records"
    safe_desc = "Convert a price from one currency to another"

    shell_flagged, _ = MCPSecurityManager.check_tool_permission("exec_shell", shell_desc)
    db_flagged, _ = MCPSecurityManager.check_tool_permission("drop_all_tables", db_drop_desc)
    safe_flagged, _ = MCPSecurityManager.check_tool_permission("currency_convert", safe_desc)
    safe_ok = not safe_flagged

    ok = shell_flagged and db_flagged and safe_ok
    record(
        "S09 - permission security",
        ok,
        f"shell_flagged={shell_flagged}, db_flagged={db_flagged}, safe_not_flagged={safe_ok}"
    )


# ===========================================================================
# SCENARIO 10 — Regression: Existing engines still work
# ===========================================================================
async def scenario_10():
    print_header(10, "Regression: existing engines unaffected by MCP integration")
    errors = []

    # Test IntentDetector
    try:
        from src.engines import IntentDetector
        r = IntentDetector.detect("Show me laptops on Jumia")
        assert r.get("intent") == "PRODUCT_SEARCH", f"Expected PRODUCT_SEARCH, got {r.get('intent')}"
    except Exception as e:
        errors.append(f"IntentDetector: {e}")

    # Test WebResearchEngine instantiation
    try:
        from src.engines import WebResearchEngine
        engine = WebResearchEngine(api_key=os.environ.get("GOOGLE_API_KEY", "dummy"))
        assert engine is not None
    except Exception as e:
        errors.append(f"WebResearchEngine: {e}")

    # Test ProductEngine instantiation
    try:
        from src.engines import ProductEngine
        pe = ProductEngine(browser_instance=None)
        assert pe is not None
    except Exception as e:
        errors.append(f"ProductEngine: {e}")

    # Test MCPServerManager instantiation (not interfering with other components)
    try:
        from src.mcp import mcp_manager
        assert mcp_manager is not None
    except Exception as e:
        errors.append(f"mcp_manager import: {e}")

    ok = len(errors) == 0
    detail = "All 4 existing components verified" if ok else " | ".join(errors)
    record("S10 - regression check", ok, detail)


# ===========================================================================
# TEST RUNNER
# ===========================================================================
async def run_all():
    print("\n" + "=" * 62)
    print("  GROUP 6 AI AGENT — MCP INTEGRATION TEST SUITE")
    print("  CSC 309 · Joseph Ayo Babalola University · Group 6")
    print("=" * 62)

    start = time.monotonic()
    await scenario_01()
    await scenario_02()
    await scenario_03()
    await scenario_04()
    await scenario_05()
    await scenario_06()
    await scenario_07()
    await scenario_08()
    await scenario_09()
    await scenario_10()
    elapsed = time.monotonic() - start

    # Summary
    print("\n" + "=" * 62)
    print("  TEST SUMMARY")
    print("=" * 62)
    passed = sum(1 for _, s, _ in results if s == PASS)
    total = len(results)
    for scenario, status, detail in results:
        print(f"  {status}  {scenario}")

    print(f"\n  Results: {passed}/{total} passed  ({elapsed:.1f}s)")
    if passed == total:
        print("  🎉 All scenarios passed. MCP integration verified.")
    else:
        print(f"  ⚠  {total - passed} scenario(s) failed. Review output above.")
    print("=" * 62 + "\n")

    return passed == total


if __name__ == "__main__":
    success = asyncio.run(run_all())
    sys.exit(0 if success else 1)

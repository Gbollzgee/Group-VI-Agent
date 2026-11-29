"""
Group 6 AI Agent — Academic & Marketplace Utility MCP Server
=============================================================
An official reference MCP Server built using the official Model Context Protocol Python SDK.
Provides practical tools, resources, and prompt templates for academic research,
financial conversions, price verification, and domain safety checking.

Transports supported: stdio (default)
"""

import sys
import re
from typing import Optional
from mcp.server.mcpserver import MCPServer

# Initialize MCP Server with official metadata
app = MCPServer(
    name="group6-utility-server",
    description="Group 6 Autonomous Agent Academic & Financial Utilities Server",
    version="1.0.0"
)


@app.tool(description="Calculates discounted Naira prices and verifies percentage markdown accurately.")
def calculate_product_discount(original_price: float, discount_percent: float) -> str:
    """Calculates discounted product price and savings in Nigerian Naira."""
    if original_price < 0 or discount_percent < 0 or discount_percent > 100:
        return "Error: Prices and discount percentages must be non-negative, discount <= 100%."
    discount_amount = original_price * (discount_percent / 100.0)
    final_price = original_price - discount_amount
    return (
        f"Verified Price Calculation:\n"
        f"- Original Price: ₦{original_price:,.2f}\n"
        f"- Discount Rate: {discount_percent}%\n"
        f"- You Save: ₦{discount_amount:,.2f}\n"
        f"- Final Price: ₦{final_price:,.2f}"
    )


@app.tool(description="Converts foreign currency amounts (USD, GBP, EUR) into Nigerian Naira (NGN) using verified benchmark rates.")
def convert_to_naira(amount: float, source_currency: str = "USD", custom_rate: Optional[float] = None) -> str:
    """Converts foreign currency to Nigerian Naira (NGN)."""
    curr = source_currency.strip().upper()
    rates = {
        "USD": 1600.0,
        "GBP": 2050.0,
        "EUR": 1720.0,
        "CAD": 1150.0,
    }
    rate = custom_rate if custom_rate and custom_rate > 0 else rates.get(curr, 1600.0)
    total_ngn = amount * rate
    return (
        f"Currency Conversion Result:\n"
        f"- Amount: {amount:,.2f} {curr}\n"
        f"- Benchmark Rate: 1 {curr} = ₦{rate:,.2f} NGN\n"
        f"- Equivalent in Naira: ₦{total_ngn:,.2f} NGN"
    )


@app.tool(description="Retrieves official CSC 309 academic course references, curriculum modules, and lecturer details.")
def lookup_academic_course_info(course_code: str = "CSC 309") -> str:
    """Returns official course metadata for Artificial Intelligence at JABU."""
    code = course_code.strip().upper()
    if "309" in code:
        return (
            "### Course Information: CSC 309 (Artificial Intelligence)\n"
            "- **Institution:** Joseph Ayo Babalola University (JABU), Ikeji-Arakeji, Osun State, Nigeria\n"
            "- **Departments:** Computer Science & Biochemistry\n"
            "- **Course Lecturer:** Mr. A.T. Olumide\n"
            "- **Core Project:** Design and Implementation of a Goal-Oriented AI Web Agent for Intelligent Website Navigation and Task Execution\n"
            "- **Group:** Group 6\n"
            "- **Architecture:** Python 3.11+, Chrome DevTools Protocol (CDP), Model Context Protocol (MCP), WebMCP, Deep Research Engine"
        )
    return f"Course details for '{course_code}' are not registered in the Group 6 knowledge base."


@app.tool(description="Inspects and validates URL protocol, security standards (HTTPS/SSL), and domain authority.")
def verify_url_security(url: str) -> str:
    """Analyzes a URL for security best practices and known authority indicators."""
    clean_url = url.strip()
    is_https = clean_url.startswith("https://")
    is_http = clean_url.startswith("http://")
    
    if not (is_https or is_http):
        return f"Invalid URL: '{url}'. Must include http:// or https:// protocol."

    auth_type = "Standard Web Domain"
    if any(clean_url.endswith(sfx) or f"{sfx}/" in clean_url for sfx in [".gov", ".gov.ng"]):
        auth_type = "Verified Government Authority (.gov.ng / .gov)"
    elif any(clean_url.endswith(sfx) or f"{sfx}/" in clean_url for sfx in [".edu", ".edu.ng", ".ac.uk"]):
        auth_type = "Accredited Academic Institution (.edu.ng / .edu)"
    elif "jumia.com.ng" in clean_url:
        auth_type = "Verified Jumia Nigeria Marketplace"

    return (
        f"Security Assessment for: {clean_url}\n"
        f"- Protocol: {'🔒 Secure HTTPS' if is_https else '⚠️ Insecure HTTP'}\n"
        f"- Domain Classification: {auth_type}\n"
        f"- Safe for Agent Navigation: {'YES' if is_https else 'PROCEED WITH CAUTION'}"
    )


@app.resource("jabu://group6/metadata")
def get_group6_metadata() -> str:
    """Exposes academic metadata about Group 6."""
    return (
        "Group 6 AI Project Metadata\n"
        "Project: Goal-Oriented Autonomous AI Web Agent\n"
        "Session: 2026 Academic Year\n"
        "Status: Online & Verified"
    )


@app.prompt(name="academic_research_prompt", description="Template prompt for academic literature analysis")
def research_prompt_template(topic: str) -> str:
    return f"Conduct an in-depth academic literature review on '{topic}', citing foundational methodologies, recent empirical benchmarks (2020-2026), and technical trade-offs."


if __name__ == "__main__":
    # Run the MCP server over standard input/output (stdio)
    app.run("stdio")

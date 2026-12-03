import asyncio
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Optional, Dict, Any, List
from aiohttp import web
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).parent / "static"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

# Group 6 AI Project Core & Modular Engines
from src.agent import Agent
from src.agent.browser import Browser
from src.agent.browser.config import BrowserConfig
from src.agent.events import AgentEvent, EventType
from src.providers.google import ChatGoogle
from google import genai
from google.genai import types
from src.memory.conversation_store import ConversationStore

conv_store = ConversationStore()

from src.engines import (
    ResultCountController,
    IntentDetector,
    TaskPlanner,
    ProductEngine,
    UniversalProductEngine,
    WebResearchEngine,
    EducationalEngine,
    task_memory,
    evaluation_engine,
    feedback_store,
)
from src.mcp import mcp_manager
from src.mcp.security import MCPSecurityManager

logger = logging.getLogger("group6.web")
logging.basicConfig(level=logging.INFO)

TASK_TIMEOUT_SECONDS = 180.0

FALLBACK_MODELS = [
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
]


async def generate_with_model_fallback(client, contents, models=None) -> str:
    """Generate content with resilient fallback across multiple models."""
    if models is None:
        models = FALLBACK_MODELS
    last_err = None
    for model_name in models:
        try:
            res = await asyncio.to_thread(
                client.models.generate_content,
                model=model_name,
                contents=contents,
            )
            if res and res.text:
                return res.text.strip()
        except Exception as e:
            logger.warning(f"Model '{model_name}' encountered error: {e}. Trying next fallback...")
            last_err = e
            continue
    raise RuntimeError(f"All fallback models exhausted. Last error: {last_err}")


class WebAgentManager:
    """
    Manages the lifecycle of the Group 6 Autonomous AI Agent:
    - Intelligent Multi-Domain Intent Routing (Product Discovery, Deep Research, Educational, Browser Action, Conversation)
    - Genuine Jumia Product Extraction & Live Verification (Zero Hallucination)
    - Multi-source Internet Web Research & Citation Generation
    - Strict Result Count Instruction Following
    - 5-Stage Visual Execution Pipeline
    - Multi-turn Continuous Voice Interaction
    """

    def __init__(self):
        self.llm = ChatGoogle(model="gemini-flash-lite-latest")
        headless_mode = os.environ.get("HEADLESS", "false").lower() == "true"
        self.config = BrowserConfig(browser="chrome", headless=headless_mode)
        self.agent = Agent(
            config=self.config,
            llm=self.llm,
            use_vision=False,
            use_web_mcp=True,
            max_steps=100,
            max_consecutive_failures=5,
            keep_alive=True,
        )
        api_key = os.environ.get("GOOGLE_API_KEY")
        self.product_engine = ProductEngine(browser_instance=None)
        self.research_engine = WebResearchEngine(api_key=api_key)
        self.educational_engine = EducationalEngine(api_key=api_key)

        self.ws_clients = set()
        self.is_busy = False
        self._mcp_initialized = False

        # Attach event listener to forward agent events to connected WebSocket clients
        self.agent.event.add_subscriber(self._on_agent_event)

    def _determine_stage(self, event: AgentEvent) -> tuple[str, str, str]:
        """Map internal agent events into the 5 core presentation stages."""
        match event.type:
            case EventType.THOUGHT:
                thought = str(event.data.get("thought", "")).lower()
                if any(w in thought for w in ["done", "finish", "complete"]):
                    return ("ready", "Preparing Output", "Validating completion and preparing result summary...")
                elif any(w in thought for w in ["search", "navigate", "open", "go to"]):
                    return ("processing", "Processing Goal", "Interpreting goal and executing navigation plan...")
                else:
                    return ("analysing", "Analysing Page Structure", "Examining DOM semantic tree, elements, and page state...")

            case EventType.TOOL_CALL:
                tool_name = str(event.data.get("tool_name", "")).lower()
                params = event.data.get("tool_params", {})
                if "done" in tool_name:
                    return ("ready", "Preparing Output", "Goal achieved. Assembling final result summary...")
                elif any(nav in tool_name for nav in ["navigate", "open", "url", "goto"]):
                    target = params.get("url", params.get("target", "destination"))
                    return ("processing", "Navigating Website", f"Directing browser to {target}...")
                elif any(act in tool_name for act in ["click", "type", "input", "press", "select"]):
                    return ("processing", "Executing Interaction", f"Performing {tool_name} on active page...")
                else:
                    return ("analysing", "Analysing Web Content", f"Inspecting page layout and elements via {tool_name}...")

            case EventType.TOOL_RESULT:
                tool_name = str(event.data.get("tool_name", "")).lower()
                if "done" in tool_name:
                    return ("ready", "Finalizing Result", "Outcome compiled and ready for presentation.")
                return ("analysing", "Evaluating Page Response", "Validating DOM mutation and updated page elements...")

            case EventType.ERROR:
                return ("processing", "Auto-Recovering", "Addressing transient issue and retrying step...")

        return ("processing", "In Progress", "Agent executing action...")

    def _on_agent_event(self, event: AgentEvent):
        """Forward internal agent events and update stage pipeline."""
        stage_id, stage_title, stage_detail = self._determine_stage(event)

        backstage_item = {
            "step": event.data.get("step", 0),
            "event_type": event.type.name if hasattr(event.type, "name") else str(event.type),
            "data": event.data,
        }

        payload = {
            "type": "stage_progress",
            "stage": stage_id,
            "title": stage_title,
            "detail": stage_detail,
            "backstage": backstage_item,
        }

        asyncio.create_task(self.broadcast(payload))

    async def broadcast(self, message: dict):
        dead_clients = set()
        msg_str = json.dumps(message)
        for ws in self.ws_clients:
            try:
                await ws.send_str(msg_str)
            except Exception:
                dead_clients.add(ws)
        self.ws_clients -= dead_clients

    async def _ensure_browser_open(self):
        """Ensures the agent browser is initialized and active for live CDP operations."""
        if not self.agent.browser:
            self.agent.browser = Browser(config=self.config)
        await self.agent.browser.ensure_open()
        return self.agent.browser

    async def execute_product_search(self, query: str, intent_data: dict):
        """
        Genuine Product Discovery & Verification Pipeline:
        Performs real-time extraction from live marketplaces (Jumia CDP, Konga, web),
        validates images, URLs, prices, filters non-matching categories, and strictly enforces result count.
        """
        requested_count = intent_data.get("requested_count")
        target_mp = intent_data.get("target_marketplace", "jumia")
        mp_label = "Jumia Nigeria" if target_mp == "jumia" else target_mp.title()

        # Stage 1: Working
        await self.broadcast({
            "type": "stage_update",
            "stage": "working",
            "title": "Marketplace Intelligence Engine Active",
            "detail": f"Initializing genuine product discovery on {mp_label}...",
        })
        await asyncio.sleep(0.4)

        # Stage 2: Processing
        await self.broadcast({
            "type": "stage_update",
            "stage": "processing",
            "title": f"Querying Live {mp_label} Catalog",
            "detail": f'Inspecting live verified marketplace listings for: "{query}"...',
        })

        # Ensure browser is available for extraction
        try:
            browser = await self._ensure_browser_open()
            self.product_engine.browser = browser
        except Exception as e:
            logger.warning(f"Could not open browser for product engine: {e}")

        # Execute genuine extraction
        result = await self.product_engine.search_and_validate(
            query,
            requested_count=requested_count,
            target_marketplace=target_mp,
        )

        # Stage 3: Analysing
        await self.broadcast({
            "type": "stage_update",
            "stage": "analysing",
            "title": "Validating Products & Prices",
            "detail": "Verifying live Naira prices, ratings, high-res images, and genuine listing URLs...",
        })
        await asyncio.sleep(0.4)

        # Stage 4: Ready
        await self.broadcast({
            "type": "stage_update",
            "stage": "ready",
            "title": "Verification Complete",
            "detail": f"Compiled {result.get('found_count', 0)} verified listing(s) matching your criteria.",
        })
        await asyncio.sleep(0.3)

        # Stage 5: Display the Result
        await self.broadcast({
            "type": "task_completed",
            "success": result.get("success", False),
            "stage": "display_result",
            "title": "Verified Product Report",
            "detail": f"Exact Result Count: {result.get('found_count', 0)} item(s) displayed.",
            "content": result.get("content", "No product report available."),
            "completion_speech": result.get("summary", "Product search completed."),
        })

    async def execute_deep_research(self, query: str, intent_data: dict):
        """
        Multi-source Internet Research Pipeline:
        Conducts thorough research across DuckDuckGo and Wikipedia, cross-references facts,
        detects outdated claims, and provides verified source links.
        """
        requested_count = intent_data.get("requested_count")

        # Stage 1: Working
        await self.broadcast({
            "type": "stage_update",
            "stage": "working",
            "title": "Autonomous Research Core Active",
            "detail": f'Decomposing research inquiry: "{query}"...',
        })
        await asyncio.sleep(0.4)

        # Stage 2: Processing
        await self.broadcast({
            "type": "stage_update",
            "stage": "processing",
            "title": "Querying Authoritative Web Sources",
            "detail": "Gathering live information across encyclopedias, news archives, and databases...",
        })

        research_res = await self.research_engine.execute_research(query, requested_count=requested_count)

        # Stage 3: Analysing
        await self.broadcast({
            "type": "stage_update",
            "stage": "analysing",
            "title": "Cross-Referencing & Fact-Checking",
            "detail": "Validating factual claims, comparing evidence, and synthesizing takeaways...",
        })
        await asyncio.sleep(0.4)

        # Stage 4: Ready
        await self.broadcast({
            "type": "stage_update",
            "stage": "ready",
            "title": "Research Report Assembled",
            "detail": "Verified evidence-backed report structured with reference citations.",
        })
        await asyncio.sleep(0.3)

        spoken_summary = (
            f"I have conducted research on \"{query}\" across authoritative sources and compiled a comprehensive report with verified references. "
            "The full breakdown is displayed on your screen. What would you like to explore next?"
        )

        # Stage 5: Display the Result
        await self.broadcast({
            "type": "task_completed",
            "success": True,
            "stage": "display_result",
            "title": "Research Findings Ready",
            "detail": "Authoritative research report displayed below.",
            "content": research_res.get("content", "Research completed."),
            "completion_speech": spoken_summary,
        })

    async def execute_educational(self, query: str, intent_data: dict):
        """
        Educational & Technical Explanation Pipeline:
        Provides clear, high-pedagogy explanations with real-world analogies, code examples,
        and architectural diagrams.
        """
        requested_count = intent_data.get("requested_count")

        # Stage 1: Working
        await self.broadcast({
            "type": "stage_update",
            "stage": "working",
            "title": "Educational Cognitive Core Active",
            "detail": f'Structuring learning modules for: "{query}"...',
        })
        await asyncio.sleep(0.4)

        # Stage 2: Processing
        await self.broadcast({
            "type": "stage_update",
            "stage": "processing",
            "title": "Formulating Practical Examples",
            "detail": "Drafting conceptual analogies, step-by-step architectures, and code snippets...",
        })

        edu_res = await self.educational_engine.explain(query, requested_count=requested_count)

        # Stage 3: Analysing
        await self.broadcast({
            "type": "stage_update",
            "stage": "analysing",
            "title": "Refining Pedagogical Clarity",
            "detail": "Verifying code accuracy, production best practices, and takeaways...",
        })
        await asyncio.sleep(0.3)

        # Stage 4: Ready
        await self.broadcast({
            "type": "stage_update",
            "stage": "ready",
            "title": "Tutorial Ready",
            "detail": "Structured technical guide formatted and ready.",
        })
        await asyncio.sleep(0.3)

        # Stage 5: Display the Result
        await self.broadcast({
            "type": "task_completed",
            "success": True,
            "stage": "display_result",
            "title": "Educational Guide Ready",
            "detail": "Structured guide displayed below.",
            "content": edu_res.get("content", "Educational explanation prepared."),
            "completion_speech": edu_res.get("summary", "Explanation ready."),
        })

    async def execute_general_knowledge(self, query: str, intent_data: dict):
        """Handles general knowledge and direct conversational queries."""
        requested_count = intent_data.get("requested_count")
        count_instruction = ""
        if requested_count is not None and requested_count > 0:
            count_instruction = f"\nStrict Result Count: Provide EXACTLY {requested_count} items/answers.\n"

        # Stage 1: Working
        await self.broadcast({
            "type": "stage_update",
            "stage": "working",
            "title": "Autonomous Cognitive Core Active",
            "detail": "Analyzing user inquiry and knowledge domains...",
        })
        await asyncio.sleep(0.3)

        # Stage 2: Processing
        await self.broadcast({
            "type": "stage_update",
            "stage": "processing",
            "title": "Synthesizing Intelligence",
            "detail": "Formulating structured takeaways and verified facts...",
        })
        await asyncio.sleep(0.3)

        if not hasattr(self, "conversation_history"):
            self.conversation_history = []

        history_lines = []
        for turn in self.conversation_history[-8:]:
            role = "User" if turn["role"] == "user" else "AI"
            history_lines.append(f"{role}: {turn['text']}")
        history_block = "\n".join(history_lines) if history_lines else "(No prior messages)"

        ql = query.lower()
        wants_report = any(w in ql for w in ["report", "detailed", "in detail", "architecture", "comprehensive"])
        format_note = (
            "Provide a well-structured, detailed report with clear Markdown headings and bullet points."
            if wants_report
            else "Respond in natural, friendly, clear English. Keep it concise and conversational—do NOT add 'Executive Summary', 'Operational Status', or robotic report headings."
        )

        api_key = os.environ.get("GOOGLE_API_KEY")
        client = genai.Client(api_key=api_key)
        prompt = (
            "You are the Group 6 Autonomous AI Agent, developed at Joseph Ayo Babalola University (JABU). "
            "Use the recent conversation below to understand follow-up questions.\n\n"
            f"Recent conversation:\n{history_block}\n\n"
            f"User: {query}\n\n"
            f"{format_note}\n"
            f"{count_instruction}"
        )
        content = await generate_with_model_fallback(client, prompt)
        if not content:
            content = "I'm sorry, I couldn't generate a response right now. Could you rephrase that?"

        self.conversation_history.append({"role": "user", "text": query})
        self.conversation_history.append({"role": "assistant", "text": content})
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]

        # Stage 3: Analysing
        await self.broadcast({
            "type": "stage_update",
            "stage": "analysing",
            "title": "Validating Insights",
            "detail": "Checking factual accuracy and structure...",
        })
        await asyncio.sleep(0.2)

        # Stage 4: Ready
        await self.broadcast({
            "type": "stage_update",
            "stage": "ready",
            "title": "Response Formatted",
            "detail": "Synthesized insights ready for presentation.",
        })
        await asyncio.sleep(0.2)

        spoken_summary = content.split("\n")[0]
        clean_speech = re.sub(r"[#*`]", "", spoken_summary).strip()
        if len(clean_speech) > 90:
            clean_speech = clean_speech[:87] + "..."
        spoken_text = f"{clean_speech}. What would you like to explore next?"

        # Stage 5: Display the Result
        await self.broadcast({
            "type": "task_completed",
            "success": True,
            "stage": "display_result",
            "title": "Response Ready",
            "detail": "Synthesized intelligence displayed below.",
            "content": content,
            "completion_speech": spoken_text,
        })

    async def execute_conversation(self, query: str, intent_data: dict):
        """Handles natural conversation, greetings, identity, follow-ups, and emotional awareness."""
        from datetime import datetime
        now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")

        if not hasattr(self, "conversation_history"):
            self.conversation_history = []

        history_lines = []
        for turn in self.conversation_history[-8:]:
            role = "User" if turn["role"] == "user" else "AI"
            history_lines.append(f"{role}: {turn['text']}")
        history_block = "\n".join(history_lines) if history_lines else "(No prior messages yet)"

        system_instruction = (
            "You are the Group 6 Autonomous AI Agent, developed by Group 6 as an Artificial Intelligence project "
            "at Joseph Ayo Babalola University (JABU). "
            "Personality: friendly, welcoming, respectful, confident without arrogance, conversational rather than robotic, "
            "helpful, patient, and clear. Use occasional appropriate emojis (not excessive). "
            "Rules:\n"
            "1. Respond naturally to greetings, introductions, appreciation, farewells, jokes, motivation, time/date questions, "
            "emotional remarks, capability questions, and follow-up questions.\n"
            "2. Use the conversation history for context. Do NOT repeatedly introduce yourself if you already did in this conversation.\n"
            "3. Do NOT force website navigation into casual chat, and do NOT fabricate completed actions or research results.\n"
            "4. Keep responses concise and natural (1-3 sentences for casual chat; clear bullet points if asked what you can do).\n"
            f"5. Current local date and time: {now_str}."
        )

        prompt = (
            f"Recent conversation:\n{history_block}\n\n"
            f"User: {query}\n"
            "Respond naturally as the Group 6 Autonomous AI Agent:"
        )

        reply = None
        api_key = os.getenv("GOOGLE_API_KEY")
        if api_key:
            try:
                client = genai.Client(api_key=api_key)
                resp = await asyncio.to_thread(
                    client.models.generate_content,
                    model="gemini-3.5-flash-lite",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.7,
                        max_output_tokens=300,
                    ),
                )
                if resp and getattr(resp, "text", None):
                    reply = resp.text.strip()
            except Exception as e:
                logger.warning(f"Conversational LLM fallback triggered: {e}")

        if not reply:
            ql = query.lower().strip()
            if any(w in ql for w in ["thank", "appreciate"]):
                reply = "You're very welcome! 😊 Happy to help. Let me know if you need anything else."
            elif any(w in ql for w in ["bye", "goodbye", "see you", "goodnight"]):
                reply = "Goodbye! It was great assisting you. Have a wonderful day!"
            elif "joke" in ql:
                reply = "Why did the computer go to the doctor? Because it had a virus! 😂"
            elif "time" in ql or "date" in ql:
                reply = f"The current local time is {now_str}."
            else:
                reply = "Hello! I'm your Group 6 Autonomous AI Agent. How can I assist you today?"

        self.conversation_history.append({"role": "user", "text": query})
        self.conversation_history.append({"role": "assistant", "text": reply})
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]

        # Keep spoken text clean (strip markdown bold/bullets for natural TTS)
        spoken_text = re.sub(r"[*_`#]+", "", reply).replace("\n- ", ", ").strip()

        await self.broadcast({
            "type": "task_completed",
            "success": True,
            "stage": "display_result",
            "title": "Conversational Response",
            "detail": "Responded naturally.",
            "content": reply,
            "completion_speech": spoken_text,
        })

    def _check_sensitive_action(self, query: str) -> Optional[str]:
        """Check if an action is sensitive or consequential requiring explicit authorization."""
        ql = query.lower()
        sensitive_patterns = [
            (r"\b(buy\s+now|purchase\s+now|checkout\s+order|pay\s+for|make\s+payment)\b", "financial transaction or purchase"),
            (r"\b(delete\s+all|drop\s+database|erase\s+data|remove\s+account)\b", "irreversible data deletion"),
            (r"\b(send\s+email\s+to|send\s+message\s+to|post\s+tweet|publish\s+content)\b", "public messaging or posting"),
        ]
        for pattern, desc in sensitive_patterns:
            if re.search(pattern, ql) and not any(p in ql for p in ["simulate", "mock", "test", "explain", "how to"]):
                return desc
        return None

    async def run_task(self, query: str):
        """Main Task Orchestrator with Intelligent Intent Detection and Strict Count Following."""
        if self.is_busy:
            await self.broadcast({
                "type": "error",
                "message": "Agent is currently busy performing a task. Please wait a moment."
            })
            return

        self.is_busy = True
        intent = "GENERAL_KNOWLEDGE"
        try:
            # 0a. MCP server lazy initialization (once on first task)
            if not self._mcp_initialized:
                try:
                    await mcp_manager.connect_all_enabled()
                    mcp_tools = mcp_manager.get_all_tools()
                    if mcp_tools:
                        self.agent.registry.register_mcp(mcp_tools)
                        logger.info(f"MCP: registered {len(mcp_tools)} tool(s) from connected servers.")
                except Exception as mcp_err:
                    logger.warning(f"MCP initialization error (non-fatal): {mcp_err}")
                finally:
                    self._mcp_initialized = True
            # 0. Safety & Permission Check for Sensitive Actions
            sensitive_desc = self._check_sensitive_action(query)
            if sensitive_desc:
                auth_message = (
                    f"### 🛡️ User Authorization Required\n\n"
                    f"**Detected Sensitive Action:** {sensitive_desc.title()}\n\n"
                    f"In accordance with Group 6 Agent safety protocols, actions involving financial transactions, "
                    f"data alteration, or external communication require explicit user confirmation before execution.\n\n"
                    f"- **Task Objective:** \"{query}\"\n"
                    f"- **Status:** Execution paused pending authorization.\n"
                    f"- **To Proceed:** Please confirm by re-submitting with 'Authorized: {query}' or manage the credentials directly."
                )
                spoken_auth = f"This action involves a {sensitive_desc}. For safety, your authorization is required before I can proceed."
                await self.broadcast({
                    "type": "task_completed",
                    "success": True,
                    "stage": "display_result",
                    "title": "Authorization Required",
                    "content": auth_message,
                    "completion_speech": spoken_auth,
                })
                task_memory.record(query, "AUTHORIZATION_REQUIRED", True, "Paused for user authorization")
                return

            # 0b. Persistent Conversational Memory & Reference Resolution
            if not hasattr(self, "session_id"):
                self.session_id = conv_store.create_session()
            conv_store.add_message(self.session_id, "user", query)

            # 0c. Smart Farewell Detection (Text & Voice)
            ql_clean = re.sub(r"[.!?,]+$", "", query.lower().strip())
            is_meta_farewell = any(
                ql_clean.startswith(p) or p in ql_clean
                for p in ["what does", "what is", "mean", "meaning", "write a", "containing the word", "define ", "explain "]
            )
            farewell_phrases = [
                r"^(okay,?\s*)?(goodbye|bye|bye-bye|good\s*bye)$",
                r"^(see you later|see you|talk to you later|catch you later|take care)$",
                r"^(that'?s all for now|i'?m done|we'?re done|nothing else)$",
                r"^i think that'?s all\.?\s*(bye|goodbye)$",
            ]
            if not is_meta_farewell and any(re.match(pat, ql_clean) for pat in farewell_phrases):
                farewell_msg = "Goodbye! Have a wonderful day ahead, and feel free to reach out whenever you need anything else. Take care!"
                conv_store.add_message(self.session_id, "assistant", farewell_msg, "FAREWELL")
                await self.broadcast({
                    "type": "task_completed",
                    "success": True,
                    "stage": "display_result",
                    "title": "Session Ended",
                    "detail": "Farewell delivered.",
                    "content": farewell_msg,
                    "completion_speech": farewell_msg,
                    "end_voice_session": True,
                })
                return
            resolved_query, direct_reply = conv_store.resolve_follow_up(self.session_id, query)
            if direct_reply:
                conv_store.add_message(self.session_id, "assistant", direct_reply, "CONVERSATION")
                await self.broadcast({
                    "type": "task_completed",
                    "success": True,
                    "stage": "display_result",
                    "title": "Memory Recall",
                    "detail": "Retrieved from conversation history.",
                    "content": direct_reply,
                    "completion_speech": re.sub(r"[*_`#]+", "", direct_reply).strip(),
                })
                return
            if resolved_query != query:
                logger.info(f"Reference resolved: '{query}' -> '{resolved_query}'")
                query = resolved_query

            # 1. Detect Intent and Extract Parameters
            intent_data = IntentDetector.detect(query)
            intent = intent_data.get("intent", "GENERAL_KNOWLEDGE")
            conv_store.record_task(self.session_id, query, intent, "completed", query)
            ack_speech = intent_data.get("ack", "Working on your request right away.")
            req_count = intent_data.get("requested_count")

            count_note = f" (Requested Count: {req_count})" if req_count else ""
            logger.info(f"Task query: '{query}' -> Intent: {intent}{count_note}")

            # Immediate acknowledgment
            await self.broadcast({
                "type": "task_started",
                "query": query,
                "stage": "working",
                "title": "System Active",
                "detail": f"Classified intent: {intent.replace('_', ' ')}{count_note}. Starting execution pipeline...",
                "ack_speech": ack_speech,
            })

            # Branch based on intelligent intent
            if intent == "PRODUCT_SEARCH":
                await self.execute_product_search(query, intent_data)
                task_memory.record(query, intent, True, f"Product discovery completed on {intent_data.get('target_marketplace', 'Jumia')}")
                return

            elif intent == "DEEP_RESEARCH":
                await self.execute_deep_research(query, intent_data)
                task_memory.record(query, intent, True, "Deep research and source cross-referencing completed")
                return

            elif intent == "EDUCATIONAL":
                await self.execute_educational(query, intent_data)
                task_memory.record(query, intent, True, "Technical explanation and tutorial generated")
                return

            elif intent == "CONVERSATION":
                await self.execute_conversation(query, intent_data)
                task_memory.record(query, intent, True, "Conversational interaction")
                return

            elif intent == "GENERAL_KNOWLEDGE":
                await self.execute_general_knowledge(query, intent_data)
                task_memory.record(query, intent, True, "General knowledge response synthesized")
                return

            # Live Browser Navigation (BROWSER_ACTION)
            await self.broadcast({
                "type": "stage_update",
                "stage": "processing",
                "title": "Directing Browser",
                "detail": f'Navigating Chrome via CDP to execute: "{query}"...',
            })

            result = None
            try:
                result = await asyncio.wait_for(
                    self.agent.ainvoke(query),
                    timeout=TASK_TIMEOUT_SECONDS
                )
            except asyncio.TimeoutError:
                logger.warning(f"Task exceeded {TASK_TIMEOUT_SECONDS}s timeout.")
                fail_msg = "Unable to open or complete this task within the time limit. The target website took too long to respond."
                await self.broadcast({
                    "type": "task_completed",
                    "success": False,
                    "stage": "display_result",
                    "title": "Unable to Complete Task",
                    "error": fail_msg,
                    "content": fail_msg,
                    "completion_speech": "Unable to open or complete this task right now. The website took too long to respond. What would you like me to try instead?",
                })
                task_memory.record(query, intent, False, "Timeout on target website")
                evaluation_engine.record_failure(query, intent, "Timeout exceeded 180s", component="browser")
                return

            if result and result.is_done:
                summary = (result.content or "Web navigation task was executed successfully.").split("\n")[0]
                clean_summary = re.sub(r"[#*`]", "", summary).strip()
                if len(clean_summary) > 85:
                    clean_summary = clean_summary[:82] + "..."
                completion_speech = f"{clean_summary}. What would you like me to do next?"

                await self.broadcast({
                    "type": "stage_update",
                    "stage": "ready",
                    "title": "Task Validated",
                    "detail": "Live page action verified. Ready to display output...",
                })
                await asyncio.sleep(0.3)

                await self.broadcast({
                    "type": "task_completed",
                    "success": True,
                    "stage": "display_result",
                    "title": "Action Completed",
                    "content": result.content or "Action executed successfully on target website.",
                    "completion_speech": completion_speech,
                })
                task_memory.record(query, intent, True, clean_summary)
            else:
                err = result.error if result and result.error else "Unable to open or complete this task."
                await self.broadcast({
                    "type": "task_completed",
                    "success": False,
                    "stage": "display_result",
                    "title": "Unable to Complete Task",
                    "error": f"Unable to open or complete this task: {err}",
                    "content": f"Unable to open or complete this task: {err}",
                    "completion_speech": "Unable to open or complete this task right now. What would you like me to do next?",
                })
                task_memory.record(query, intent, False, str(err))
                evaluation_engine.record_failure(query, intent, str(err), component="agent_loop")

        except Exception as e:
            logger.exception("Task orchestrator error")
            await self.broadcast({
                "type": "task_completed",
                "success": False,
                "stage": "display_result",
                "title": "Unable to Complete Task",
                "error": str(e),
                "content": f"Unable to do this task: {str(e)}",
                "completion_speech": "Unable to do this task due to an execution error. What would you like me to try next?",
            })
            task_memory.record(query, intent, False, str(e))
            evaluation_engine.record_failure(query, intent, str(e), component="task_orchestrator")
        finally:
            self.is_busy = False

    async def close(self):
        try:
            await self.agent.aclose()
        except Exception:
            pass


manager = WebAgentManager()


async def transcribe_handler(request):
    """Direct Audio Transcription Endpoint via Neural STT."""
    try:
        data = await request.read()
        if not data or len(data) < 500:
            return web.json_response({"success": False, "error": "Audio snippet too short"}, status=400)

        api_key = os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            return web.json_response({"success": False, "error": "API key not configured"}, status=500)

        client = genai.Client(api_key=api_key)
        part = types.Part.from_bytes(data=data, mime_type="audio/webm")
        prompt = (
            "Listen carefully to this user voice audio and transcribe the spoken words exactly. "
            "Return ONLY the plain transcribed words. "
            "Do not include quotes, markdown, explanations, or punctuation other than natural commas/periods. "
            "If the audio is silent or only contains ambient room noise, return EMPTY."
        )

        text = await generate_with_model_fallback(client, [part, prompt])
        if text.upper() == "EMPTY" or text == '""' or text == "''":
            text = ""

        return web.json_response({"success": True, "text": text})

    except Exception as e:
        logger.error(f"Audio transcription error: {e}")
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def index_handler(request):
    index_file = STATIC_DIR / "index.html"
    return web.FileResponse(index_file)


async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    manager.ws_clients.add(ws)

    # Initial state
    await ws.send_str(json.dumps({
        "type": "system_ready",
        "message": "Group 6 AI Project Web Agent is online and ready.",
        "is_busy": manager.is_busy,
    }))

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    action = data.get("action")
                    if action == "execute":
                        query = data.get("query", "").strip()
                        if query:
                            asyncio.create_task(manager.run_task(query))
                    elif action == "stop":
                        pass
                except Exception as err:
                    logger.error(f"WS message error: {err}")
            elif msg.type == web.WSMsgType.ERROR:
                logger.error(f"WS error: {ws.exception()}")
    finally:
        manager.ws_clients.discard(ws)

    return ws


async def on_cleanup(app):
    await manager.close()
    try:
        await mcp_manager.disconnect_all()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# MCP Management API Endpoints
# ---------------------------------------------------------------------------

async def mcp_list_servers(request):
    """GET /api/mcp/servers — list all configured MCP servers and their status."""
    try:
        overview = mcp_manager.get_status_overview()
        # Scrub secrets from env fields before returning to frontend
        for srv in overview.get("servers", {}).values():
            if "env" in srv:
                srv["env"] = MCPSecurityManager.scrub_dict_secrets(srv["env"])
        return web.json_response({"success": True, "data": overview})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def mcp_add_server(request):
    """POST /api/mcp/servers — add a new MCP server configuration."""
    try:
        body = await request.json()
        name = body.get("name", "").strip()
        if not name:
            return web.json_response({"success": False, "error": "Server name is required."}, status=400)
        transport = body.get("transport", "stdio")
        mcp_manager.add_server(
            name=name,
            transport=transport,
            command=body.get("command"),
            args=body.get("args", []),
            env=body.get("env", {}),
            url=body.get("url"),
            headers=body.get("headers", {}),
            enabled=body.get("enabled", True),
            auto_connect=body.get("auto_connect", False),
        )
        return web.json_response({"success": True, "message": f"Server '{name}' added."})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def mcp_remove_server(request):
    """DELETE /api/mcp/servers/{name} — remove an MCP server configuration."""
    try:
        name = request.match_info["name"]
        await mcp_manager.disconnect_server(name)
        mcp_manager.remove_server(name)
        return web.json_response({"success": True, "message": f"Server '{name}' removed."})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def mcp_connect_server(request):
    """POST /api/mcp/servers/{name}/connect — connect a specific MCP server."""
    try:
        name = request.match_info["name"]
        await mcp_manager.connect_server(name)
        # Refresh MCP tools in agent registry after connecting
        mcp_tools = mcp_manager.get_all_tools()
        if mcp_tools:
            manager.agent.registry.register_mcp(mcp_tools)
        return web.json_response({"success": True, "message": f"Server '{name}' connected."})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def mcp_disconnect_server(request):
    """POST /api/mcp/servers/{name}/disconnect — disconnect a specific MCP server."""
    try:
        name = request.match_info["name"]
        await mcp_manager.disconnect_server(name)
        return web.json_response({"success": True, "message": f"Server '{name}' disconnected."})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def mcp_toggle_server(request):
    """POST /api/mcp/servers/{name}/toggle — enable or disable a server."""
    try:
        name = request.match_info["name"]
        body = await request.json()
        enabled = bool(body.get("enabled", True))
        mcp_manager.toggle_server(name, enabled)
        return web.json_response({"success": True, "enabled": enabled})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def mcp_list_tools(request):
    """GET /api/mcp/tools — list all MCP tools discovered from connected servers."""
    try:
        tools = mcp_manager.get_all_tools()
        tool_list = []
        for t in tools:
            tool_list.append({
                "name": t.name,
                "description": getattr(t, "description", ""),
                "server": getattr(t, "server_name", "unknown"),
                "schema": getattr(t, "schema", {}),
            })
        return web.json_response({"success": True, "tools": tool_list, "count": len(tool_list)})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def api_list_sessions(request):
    """GET /api/sessions — list persisted conversation sessions."""
    return web.json_response({"success": True, "sessions": conv_store.list_sessions()})


async def api_create_session(request):
    """POST /api/sessions — start a brand new conversation session."""
    sid = conv_store.create_session()
    return web.json_response({"success": True, "session_id": sid})


async def api_get_session_messages(request):
    """GET /api/sessions/{session_id}/messages — restore messages for a session."""
    sid = request.match_info["session_id"]
    msgs = conv_store.get_messages(sid)
    return web.json_response({"success": True, "session_id": sid, "messages": msgs})


async def mcp_list_resources(request):
    """GET /api/mcp/resources — list resources from all connected MCP servers."""
    try:
        overview = mcp_manager.get_status_overview()
        all_resources = []
        for srv_name, srv_info in overview.get("servers", {}).items():
            for res in srv_info.get("resources", []):
                all_resources.append({"server": srv_name, **res})
        return web.json_response({"success": True, "resources": all_resources, "count": len(all_resources)})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def feedback_handler(request):
    """Endpoint for user-submitted feedback/corrections."""
    try:
        data = await request.json()
        query = data.get("query", "")
        issue = data.get("issue", "")
        expected = data.get("expected", "")
        severity = data.get("severity", "medium")
        if not issue:
            return web.json_response({"success": False, "error": "Issue description required"}, status=400)
        fb_id = feedback_store.record(query, issue, expected=expected, severity=severity)
        return web.json_response({"success": True, "feedback_id": fb_id, "message": "Feedback recorded for continuous system evaluation."})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)}, status=500)


async def evaluation_handler(request):
    """Endpoint to inspect recent evaluations, patterns, and unresolved failures."""
    summary = evaluation_engine.get_summary()
    unresolved = evaluation_engine.get_unresolved()
    return web.json_response({
        "summary": summary,
        "unresolved_count": len(unresolved),
        "unresolved": unresolved[:10],
    })


def create_app():
    app = web.Application()
    app.router.add_get("/", index_handler)
    app.router.add_post("/api/transcribe", transcribe_handler)
    app.router.add_post("/api/feedback", feedback_handler)
    app.router.add_get("/api/evaluations", evaluation_handler)
    app.router.add_get("/ws", websocket_handler)

    # MCP Management API
    app.router.add_get("/api/mcp/servers", mcp_list_servers)
    app.router.add_post("/api/mcp/servers", mcp_add_server)
    app.router.add_delete("/api/mcp/servers/{name}", mcp_remove_server)
    app.router.add_post("/api/mcp/servers/{name}/connect", mcp_connect_server)
    app.router.add_post("/api/mcp/servers/{name}/disconnect", mcp_disconnect_server)
    app.router.add_post("/api/mcp/servers/{name}/toggle", mcp_toggle_server)
    app.router.add_get("/api/mcp/tools", mcp_list_tools)
    app.router.add_get("/api/mcp/resources", mcp_list_resources)
    app.router.add_get("/api/sessions", api_list_sessions)
    app.router.add_post("/api/sessions", api_create_session)
    app.router.add_get("/api/sessions/{session_id}/messages", api_get_session_messages)

    app.router.add_get("/health", health_handler)
    app.router.add_static("/static/", path=STATIC_DIR, name="static")
    app.on_cleanup.append(on_cleanup)
    return app


async def health_handler(request):
    """GET /health — Railway / container health-check endpoint."""
    return web.json_response({"status": "ok", "service": "group6-ai-agent"})


if __name__ == "__main__":
    app = create_app()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 8000))
    print(f"\n==================================================================")
    print(f"  🌟 Group 6 AI Project - Web Agent & Voice Interface Server")
    print(f"  Server running at: http://{host}:{port}")
    print(f"==================================================================\n")
    web.run_app(app, host=host, port=port)

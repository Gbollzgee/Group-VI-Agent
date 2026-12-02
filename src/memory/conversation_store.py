"""
Persistent Conversational Memory, Session Management & Reference Resolution
for Group 6 Autonomous AI Agent (SQLite-backed, zero external dependencies).
"""

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


_DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "conversations.db"

_SECRET_PATTERN = re.compile(
    r"(ash_live_[A-Za-z0-9_]+|AIza[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9\-._~+/]+=*)",
    re.IGNORECASE,
)


def _scrub_secrets(text: str) -> str:
    if not text:
        return ""
    return _SECRET_PATTERN.sub("[REDACTED_SECRET]", text)


_KNOWN_APPS = {
    "whatsapp": "https://web.whatsapp.com/",
    "youtube": "https://www.youtube.com/",
    "google": "https://www.google.com/",
    "jumia": "https://www.jumia.com.ng/",
    "jabu": "https://eportal.jabu.edu.ng/",
    "gmail": "https://mail.google.com/",
    "github": "https://github.com/",
}


def _extract_urls(text: str) -> List[str]:
    if not text:
        return []
    urls = re.findall(r"https?://[^\s\)\]\">]+", text)
    lower = text.lower()
    for app, url in _KNOWN_APPS.items():
        if re.search(rf"\b{app}\b", lower) and url not in urls:
            urls.append(url)
    return list(dict.fromkeys(urls))


class ConversationStore:
    """SQLite-backed persistent store for sessions, messages, and structured task entities."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or _DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    topic TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    intent TEXT DEFAULT '',
                    timestamp REAL NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                );
                CREATE TABLE IF NOT EXISTS task_records (
                    task_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    objective TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    status TEXT NOT NULL,
                    discovered_urls TEXT DEFAULT '[]',
                    products TEXT DEFAULT '[]',
                    summary TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                );
                """
            )

    def create_session(self, title: str = "New Conversation") -> str:
        sid = f"sess_{int(time.time())}_{uuid.uuid4().hex[:8]}"
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (session_id, title, topic, created_at, updated_at) VALUES (?, ?, '', ?, ?)",
                (sid, title[:80], now, now),
            )
        return sid

    def ensure_session(self, session_id: Optional[str]) -> str:
        if session_id:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT session_id FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if row:
                    return session_id
        return self.create_session()

    def list_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT session_id, title, topic, created_at, updated_at FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def add_message(self, session_id: str, role: str, content: str, intent: str = "") -> None:
        sid = self.ensure_session(session_id)
        now = time.time()
        clean = _scrub_secrets(content)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, intent, timestamp) VALUES (?, ?, ?, ?, ?)",
                (sid, role, clean, intent, now),
            )
            # Auto-title session from first meaningful user message
            if role == "user":
                sess = conn.execute("SELECT title FROM sessions WHERE session_id = ?", (sid,)).fetchone()
                if sess and sess["title"] == "New Conversation" and len(clean.strip()) > 2:
                    new_title = clean.strip()[:60] + ("..." if len(clean.strip()) > 60 else "")
                    conn.execute(
                        "UPDATE sessions SET title = ?, updated_at = ? WHERE session_id = ?",
                        (new_title, now, sid),
                    )
                else:
                    conn.execute("UPDATE sessions SET updated_at = ? WHERE session_id = ?", (now, sid))

    def get_messages(self, session_id: str, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content, intent, timestamp FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def record_task(
        self,
        session_id: str,
        objective: str,
        intent: str,
        status: str,
        summary: str = "",
        urls: Optional[List[str]] = None,
        products: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        sid = self.ensure_session(session_id)
        tid = f"task_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        found_urls = urls if urls is not None else _extract_urls(summary)
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO task_records
                   (task_id, session_id, objective, intent, status, discovered_urls, products, summary, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tid,
                    sid,
                    _scrub_secrets(objective),
                    intent,
                    status,
                    json.dumps(found_urls),
                    json.dumps(products or []),
                    _scrub_secrets(summary[:2000]),
                    time.time(),
                ),
            )
        return tid

    def get_recent_tasks(self, session_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM task_records WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["discovered_urls"] = json.loads(d.get("discovered_urls") or "[]")
                d["products"] = json.loads(d.get("products") or "[]")
                out.append(d)
            return out

    def resolve_follow_up(self, session_id: str, query: str) -> Tuple[str, Optional[str]]:
        """
        Inspects `query` against recent tasks/URLs in `session_id`.
        Returns (resolved_query, direct_memory_answer_if_any).
        """
        ql = query.lower().strip()
        tasks = self.get_recent_tasks(session_id, limit=5)

        # 1. Recall / summary questions
        if any(p in ql for p in ["what did we discuss", "what were we doing", "where did we stop", "do you remember"]):
            if not tasks:
                return query, "We haven't run any tasks in this conversation yet. What would you like to work on?"
            summary_lines = [f"- **{t['objective']}** ({t['status']})" for t in tasks[:3]]
            return query, "Here is what we worked on earlier in this session:\n" + "\n".join(summary_lines)

        # 2. "Open the site" / "Open it" -> resolve to most recent discovered URL
        if re.search(r"\b(open|visit|go to)\s+(the\s+site|it|that\s+website|that\s+site|the\s+website)\b", ql):
            for t in tasks:
                if t["discovered_urls"]:
                    url = t["discovered_urls"][0]
                    return f"Open {url}", None

        # 3. Ordinal product/result references ("open the second one", "first one")
        ord_map = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}
        for word, idx in ord_map.items():
            if word in ql and ("one" in ql or "result" in ql or "product" in ql or "link" in ql):
                for t in tasks:
                    if len(t["discovered_urls"]) > idx:
                        url = t["discovered_urls"][idx]
                        return f"Open {url}", None

        return query, None

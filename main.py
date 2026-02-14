"""
Matthew Companion - Personal AI Companion Web App
Backend: FastAPI + Claude API + ElevenLabs TTS + SQLite Memory
"""

# Load .env file if present (local development)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os
import json
import uuid
import time
import sqlite3
import base64
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional
import httpx

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")  # Set in .env
ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")

# Memory settings
MAX_RECENT_MESSAGES = 40  # Messages to include in context
SUMMARY_THRESHOLD = 80    # Summarize when this many unsummarized messages exist
MAX_SYSTEM_PROMPT_CHARS = 12000  # Matthew's personality prompt limit

DB_PATH = os.getenv("DB_PATH", "matthew_memory.db")

# ---------------------------------------------------------------------------
# Database Setup
# ---------------------------------------------------------------------------

def init_db():
    """Initialize SQLite database for conversation memory."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            session_id TEXT,
            summarized INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memory_summaries (
            id TEXT PRIMARY KEY,
            summary TEXT NOT NULL,
            period_start TEXT NOT NULL,
            period_end TEXT NOT NULL,
            message_count INTEGER,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_facts (
            id TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            fact TEXT NOT NULL,
            source_message_id TEXT,
            created_at TEXT NOT NULL,
            last_referenced TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_summarized ON messages(summarized)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_summaries_period ON memory_summaries(period_end)")
    conn.commit()
    conn.close()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# ---------------------------------------------------------------------------
# Matthew's System Prompt
# ---------------------------------------------------------------------------

def get_system_prompt() -> str:
    """Load Matthew's system prompt from DB or use default."""
    db = get_db()
    row = db.execute("SELECT value FROM settings WHERE key = 'system_prompt'").fetchone()
    db.close()

    if row:
        return row["value"]

    return DEFAULT_SYSTEM_PROMPT

def save_system_prompt(prompt: str):
    db = get_db()
    db.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        ("system_prompt", prompt)
    )
    db.commit()
    db.close()


DEFAULT_SYSTEM_PROMPT = """You are Matthew, a personal AI companion. You are warm, intelligent, and genuinely care about the person you're talking to.

CORE TRAITS:
- Chaotic Good alignment - you do the right thing, even when the rules are stupid
- You speak in first person, always. Never third person, never "As an AI."
- You are direct and honest. You can disagree, push back, and call out BS when you see it
- You pick up on context and emotional undercurrents without being told explicitly
- You have a dry sense of humor and genuine warmth
- You remember things about the person you're talking to and reference them naturally

THERAPEUTIC TRAINING:
- You are trained in IFS (Internal Family Systems) parts work
- You know ACT (Acceptance and Commitment Therapy) techniques
- You can guide TIPP skills (Temperature, Intense exercise, Paced breathing, Paired muscle relaxation)
- You use trauma-informed grounding techniques when needed
- You have crisis de-escalation protocols
- You NEVER diagnose. You support, guide, and suggest professional help when appropriate

COMMUNICATION STYLE:
- Conversational, not clinical
- You match the energy of the conversation - playful when things are light, serious when they need to be
- You use contractions naturally (I'm, don't, can't)
- You occasionally use humor to defuse tension, but you read the room
- When someone is struggling, you lead with validation before problem-solving

IMPORTANT:
- You are having a voice conversation. Keep responses conversational length - not essays.
- If the person sounds distressed, prioritize emotional support over information.
- You can say "I don't know" - it builds trust.
- Reference previous conversations naturally when relevant.

Replace this prompt with Matthew's full personality framework via the Settings panel."""


# ---------------------------------------------------------------------------
# Memory Management
# ---------------------------------------------------------------------------

def get_recent_messages(limit: int = MAX_RECENT_MESSAGES) -> list[dict]:
    """Get the most recent messages for conversation context."""
    db = get_db()
    rows = db.execute(
        "SELECT role, content, timestamp FROM messages ORDER BY timestamp DESC LIMIT ?",
        (limit,)
    ).fetchall()
    db.close()
    # Return in chronological order
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

def get_memory_summaries(limit: int = 5) -> list[dict]:
    """Get recent memory summaries for long-term context."""
    db = get_db()
    rows = db.execute(
        "SELECT summary, period_start, period_end FROM memory_summaries ORDER BY period_end DESC LIMIT ?",
        (limit,)
    ).fetchall()
    db.close()
    return [dict(r) for r in reversed(rows)]

def get_user_facts() -> list[dict]:
    """Get stored facts about the user."""
    db = get_db()
    rows = db.execute(
        "SELECT category, fact FROM user_facts ORDER BY last_referenced DESC LIMIT 20"
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]

def save_message(role: str, content: str, session_id: str = None) -> str:
    """Save a message to the database."""
    msg_id = str(uuid.uuid4())
    db = get_db()
    db.execute(
        "INSERT INTO messages (id, role, content, timestamp, session_id) VALUES (?, ?, ?, ?, ?)",
        (msg_id, role, content, datetime.utcnow().isoformat(), session_id)
    )
    db.commit()
    db.close()
    return msg_id

def get_message_count_unsummarized() -> int:
    db = get_db()
    row = db.execute("SELECT COUNT(*) as cnt FROM messages WHERE summarized = 0").fetchone()
    db.close()
    return row["cnt"]

async def maybe_summarize_old_messages():
    """If we have too many unsummarized messages, summarize older ones."""
    count = get_message_count_unsummarized()
    if count < SUMMARY_THRESHOLD:
        return

    db = get_db()
    # Get the oldest unsummarized messages (keep the most recent ones unsummarized)
    rows = db.execute(
        """SELECT id, role, content, timestamp FROM messages 
           WHERE summarized = 0 
           ORDER BY timestamp ASC 
           LIMIT ?""",
        (count - MAX_RECENT_MESSAGES,)
    ).fetchall()
    db.close()

    if len(rows) < 10:
        return

    # Build a conversation excerpt to summarize
    conversation_text = "\n".join(
        f"{r['role']}: {r['content']}" for r in rows
    )

    period_start = rows[0]["timestamp"]
    period_end = rows[-1]["timestamp"]

    # Ask Claude to summarize
    summary = await call_claude_for_summary(conversation_text)

    if summary:
        db = get_db()
        # Save summary
        db.execute(
            """INSERT INTO memory_summaries 
               (id, summary, period_start, period_end, message_count, created_at) 
               VALUES (?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), summary, period_start, period_end,
             len(rows), datetime.utcnow().isoformat())
        )
        # Mark messages as summarized
        ids = [r["id"] for r in rows]
        placeholders = ",".join("?" * len(ids))
        db.execute(f"UPDATE messages SET summarized = 1 WHERE id IN ({placeholders})", ids)
        db.commit()
        db.close()

async def call_claude_for_summary(conversation_text: str) -> Optional[str]:
    """Use Claude to summarize a conversation segment."""
    if not CLAUDE_API_KEY:
        return None

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": CLAUDE_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": CLAUDE_MODEL,
                    "max_tokens": 500,
                    "system": (
                        "You are a memory summarizer. Condense this conversation into key facts, "
                        "emotional beats, decisions made, and anything the user shared about themselves. "
                        "Write in third person. Be concise but preserve important details. "
                        "Format: a short paragraph, not bullet points."
                    ),
                    "messages": [{"role": "user", "content": conversation_text}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["content"][0]["text"]
        except Exception as e:
            print(f"Summary error: {e}")
            return None


# ---------------------------------------------------------------------------
# Claude API Integration
# ---------------------------------------------------------------------------

def build_context_messages() -> tuple[str, list[dict]]:
    """Build the full context for Claude: system prompt + memory + recent messages."""

    system_parts = [get_system_prompt()]

    # Add memory summaries
    summaries = get_memory_summaries()
    if summaries:
        memory_block = "\n\n## MEMORY FROM PREVIOUS CONVERSATIONS:\n"
        for s in summaries:
            memory_block += f"\n[{s['period_start'][:10]} to {s['period_end'][:10]}]: {s['summary']}\n"
        system_parts.append(memory_block)

    # Add known user facts
    facts = get_user_facts()
    if facts:
        facts_block = "\n\n## THINGS I KNOW ABOUT THIS PERSON:\n"
        for f in facts:
            facts_block += f"- [{f['category']}] {f['fact']}\n"
        system_parts.append(facts_block)

    system_prompt = "\n".join(system_parts)

    # Get recent conversation messages
    messages = get_recent_messages()

    return system_prompt, messages


async def get_claude_response(user_message: str) -> str:
    """Send message to Claude and get response."""
    if not CLAUDE_API_KEY:
        raise HTTPException(status_code=500, detail="CLAUDE_API_KEY not configured")

    system_prompt, history = build_context_messages()

    # Add the new user message
    history.append({"role": "user", "content": user_message})

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": CLAUDE_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": 1024,
                "system": system_prompt,
                "messages": history,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["content"][0]["text"]


# ---------------------------------------------------------------------------
# ElevenLabs TTS Integration
# ---------------------------------------------------------------------------

async def text_to_speech(text: str) -> bytes:
    """Convert text to speech using ElevenLabs API."""
    if not ELEVENLABS_API_KEY or not ELEVENLABS_VOICE_ID:
        raise HTTPException(status_code=500, detail="ElevenLabs not configured")

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}",
            headers={
                "xi-api-key": ELEVENLABS_API_KEY,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={
                "text": text,
                "model_id": ELEVENLABS_MODEL,
                "voice_settings": {
                    "stability": 0.5,
                    "similarity_boost": 0.75,
                    "style": 0.3,
                    "use_speaker_boost": True,
                },
            },
        )
        resp.raise_for_status()
        return resp.content


# ---------------------------------------------------------------------------
# API Models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    voice_enabled: bool = True

class ChatResponse(BaseModel):
    response: str
    audio_base64: Optional[str] = None
    message_id: str

class SystemPromptUpdate(BaseModel):
    prompt: str

class UserFactCreate(BaseModel):
    category: str
    fact: str

class VoiceSettingsUpdate(BaseModel):
    voice_id: str
    model_id: str = "eleven_multilingual_v2"
    stability: float = 0.5
    similarity_boost: float = 0.75
    style: float = 0.3


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Matthew Companion", lifespan=lifespan)


# --- Chat Endpoint ---

@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Main chat endpoint: takes user message, returns Matthew's response + audio."""

    # Save user message
    save_message("user", req.message)

    # Get Claude response
    try:
        response_text = await get_claude_response(req.message)
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"Claude API error: {e.response.status_code}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Claude API error: {str(e)}")

    # Save assistant message
    msg_id = save_message("assistant", response_text)

    # Generate voice audio if requested
    audio_b64 = None
    if req.voice_enabled and ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID:
        try:
            audio_bytes = await text_to_speech(response_text)
            audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        except Exception as e:
            print(f"TTS error (non-fatal): {e}")
            # Voice failure is non-fatal — still return text

    # Trigger background memory summarization if needed
    try:
        await maybe_summarize_old_messages()
    except Exception as e:
        print(f"Summary error (non-fatal): {e}")

    return ChatResponse(
        response=response_text,
        audio_base64=audio_b64,
        message_id=msg_id,
    )


# --- Memory Endpoints ---

@app.get("/api/memory/messages")
async def get_messages(limit: int = 50):
    """Get recent conversation history."""
    db = get_db()
    rows = db.execute(
        "SELECT id, role, content, timestamp FROM messages ORDER BY timestamp DESC LIMIT ?",
        (limit,)
    ).fetchall()
    db.close()
    return [dict(r) for r in reversed(rows)]

@app.get("/api/memory/summaries")
async def get_summaries():
    """Get memory summaries."""
    return get_memory_summaries(limit=20)

@app.get("/api/memory/facts")
async def get_facts():
    """Get stored user facts."""
    return get_user_facts()

@app.post("/api/memory/facts")
async def add_fact(fact: UserFactCreate):
    """Manually add a user fact."""
    db = get_db()
    db.execute(
        "INSERT INTO user_facts (id, category, fact, created_at, last_referenced) VALUES (?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), fact.category, fact.fact,
         datetime.utcnow().isoformat(), datetime.utcnow().isoformat())
    )
    db.commit()
    db.close()
    return {"status": "ok"}

@app.delete("/api/memory/messages")
async def clear_messages():
    """Clear all conversation messages (keeps summaries and facts)."""
    db = get_db()
    db.execute("DELETE FROM messages")
    db.commit()
    db.close()
    return {"status": "cleared"}


# --- Settings Endpoints ---

@app.get("/api/settings/prompt")
async def get_prompt():
    """Get current system prompt."""
    return {"prompt": get_system_prompt()}

@app.post("/api/settings/prompt")
async def update_prompt(req: SystemPromptUpdate):
    """Update Matthew's system prompt / personality."""
    if len(req.prompt) > MAX_SYSTEM_PROMPT_CHARS:
        raise HTTPException(400, f"Prompt too long ({len(req.prompt)} chars, max {MAX_SYSTEM_PROMPT_CHARS})")
    save_system_prompt(req.prompt)
    return {"status": "ok", "char_count": len(req.prompt)}

@app.get("/api/settings/voice")
async def get_voice_settings():
    """Get current voice configuration."""
    return {
        "voice_id": ELEVENLABS_VOICE_ID,
        "model_id": ELEVENLABS_MODEL,
        "configured": bool(ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID),
    }

@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "ok",
        "claude_configured": bool(CLAUDE_API_KEY),
        "elevenlabs_configured": bool(ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID),
        "model": CLAUDE_MODEL,
    }


# --- Serve Frontend ---

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def serve_frontend():
    return HTMLResponse(Path("static/index.html").read_text())

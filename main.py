#!/usr/bin/env python3
"""
Matthew Companion - AI Chat Application
FastAPI backend with Claude AI and ElevenLabs TTS integration
"""

import os
import sqlite3
import base64
from datetime import datetime, timedelta
from typing import Optional, List
from contextlib import contextmanager, asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration from environment
CLAUDE_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-20241022")
DB_PATH = os.getenv("DB_PATH", "matthew_memory.db")
DEFAULT_SYSTEM_PROMPT = """You are Matthew, a thoughtful and empathetic AI companion. You engage in natural conversations, remember context, and provide helpful, insightful responses."""

# Request/Response Models
class ChatRequest(BaseModel):
    message: str
    voice_enabled: bool = False

class ChatResponse(BaseModel):
    response: str
    audio_base64: Optional[str] = None
    message_id: int

class Fact(BaseModel):
    category: str
    fact: str

class Summary(BaseModel):
    period_start: str
    period_end: str
    summary: str

class Message(BaseModel):
    role: str
    content: str

class PromptUpdate(BaseModel):
    prompt: str

class PromptResponse(BaseModel):
    prompt: str

class VoiceResponse(BaseModel):
    voice_id: str

class HealthResponse(BaseModel):
    claude_configured: bool
    elevenlabs_configured: bool
    model: str

# Database functions
@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    """Initialize database tables if they don't exist."""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Messages table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Facts table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                fact TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Summaries table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period_start DATETIME NOT NULL,
                period_end DATETIME NOT NULL,
                summary TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        
        # Initialize default system prompt if not exists
        cursor.execute("""
            INSERT OR IGNORE INTO settings (key, value) 
            VALUES ('system_prompt', ?)
        """, (DEFAULT_SYSTEM_PROMPT,))
        
        conn.commit()

def save_message(role: str, content: str) -> int:
    """Save a message to the database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO messages (role, content) VALUES (?, ?)",
            (role, content)
        )
        conn.commit()
        return cursor.lastrowid

def save_message_pair(user_message: str, assistant_message: str) -> int:
    """Save a user-assistant message pair atomically in a transaction."""
    with get_db() as conn:
        cursor = conn.cursor()
        # Start transaction (implicit with sqlite3)
        cursor.execute(
            "INSERT INTO messages (role, content) VALUES (?, ?)",
            ("user", user_message)
        )
        cursor.execute(
            "INSERT INTO messages (role, content) VALUES (?, ?)",
            ("assistant", assistant_message)
        )
        assistant_id = cursor.lastrowid
        conn.commit()
        return assistant_id

def get_recent_messages(limit: int = 10) -> List[dict]:
    """Get recent messages from database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT role, content FROM messages 
            ORDER BY timestamp DESC LIMIT ?
        """, (limit,))
        messages = cursor.fetchall()
        # Reverse to get chronological order
        return [{"role": msg["role"], "content": msg["content"]} for msg in reversed(messages)]

def get_all_facts() -> List[dict]:
    """Get all facts from database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT category, fact FROM facts ORDER BY timestamp DESC")
        return [{"category": row["category"], "fact": row["fact"]} for row in cursor.fetchall()]

def save_fact(category: str, fact: str):
    """Save a fact to the database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO facts (category, fact) VALUES (?, ?)",
            (category, fact)
        )
        conn.commit()

def get_summaries() -> List[dict]:
    """Get all summaries from database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT period_start, period_end, summary 
            FROM summaries 
            ORDER BY period_end DESC
        """)
        return [{
            "period_start": row["period_start"],
            "period_end": row["period_end"],
            "summary": row["summary"]
        } for row in cursor.fetchall()]

def save_summary(period_start: str, period_end: str, summary: str):
    """Save a summary to the database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO summaries (period_start, period_end, summary) VALUES (?, ?, ?)",
            (period_start, period_end, summary)
        )
        conn.commit()

def get_setting(key: str) -> Optional[str]:
    """Get a setting value from database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else None

def set_setting(key: str, value: str):
    """Set a setting value in database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, value)
        )
        conn.commit()

def clear_messages():
    """Clear all messages from database."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM messages")
        conn.commit()

def build_context_messages() -> List[dict]:
    """Build context for Claude API from recent messages, summaries, and facts."""
    messages = []
    
    # Add summaries as context
    summaries = get_summaries()
    if summaries:
        summary_text = "Previous conversation summaries:\n"
        for s in summaries[-3:]:  # Last 3 summaries
            summary_text += f"- {s['summary']}\n"
        messages.append({"role": "user", "content": summary_text})
        messages.append({"role": "assistant", "content": "I remember those conversations."})
    
    # Add facts as context
    facts = get_all_facts()
    if facts:
        facts_text = "Things I should remember about you:\n"
        for f in facts[-10:]:  # Last 10 facts
            facts_text += f"- [{f['category']}] {f['fact']}\n"
        messages.append({"role": "user", "content": facts_text})
        messages.append({"role": "assistant", "content": "I'll keep that in mind."})
    
    # Add recent messages
    recent = get_recent_messages(limit=10)
    messages.extend(recent)
    
    return messages

async def get_claude_response(user_message: str) -> str:
    """Get response from Claude API."""
    if not CLAUDE_API_KEY:
        raise HTTPException(status_code=500, detail="Claude API key not configured")
    
    # Build context from database (this should NOT include the current user_message yet)
    history = build_context_messages()
    
    # Now append the current user message
    history.append({"role": "user", "content": user_message})
    
    # Get system prompt
    system_prompt = get_setting("system_prompt") or DEFAULT_SYSTEM_PROMPT
    
    # Call Claude API
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": CLAUDE_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": 4096,
                "system": system_prompt,
                "messages": history,
            },
            timeout=60.0,
        )
        response.raise_for_status()
        data = response.json()
        return data["content"][0]["text"]

async def text_to_speech(text: str) -> bytes:
    """Convert text to speech using ElevenLabs API."""
    if not ELEVENLABS_API_KEY or not ELEVENLABS_VOICE_ID:
        raise HTTPException(status_code=500, detail="ElevenLabs not configured")
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}",
            headers={
                "xi-api-key": ELEVENLABS_API_KEY,
                "Content-Type": "application/json",
            },
            json={
                "text": text,
                "model_id": "eleven_monolingual_v1",
                "voice_settings": {
                    "stability": 0.5,
                    "similarity_boost": 0.75
                }
            },
            timeout=30.0,
        )
        response.raise_for_status()
        return response.content

async def maybe_summarize_old_messages():
    """Summarize old messages if needed (simplified implementation)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM messages")
        count = cursor.fetchone()["count"]
        
        # If more than 50 messages, we could trigger summarization
        # For now, this is a no-op to keep it simple
        if count > 50:
            # In a full implementation, we would:
            # 1. Get old messages
            # 2. Send to Claude for summarization
            # 3. Save summary
            # 4. Delete old messages
            pass

# Lifespan event handler
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database on startup."""
    init_db()
    yield
    # Cleanup code would go here if needed

# API Endpoints

# Initialize FastAPI app with lifespan
app = FastAPI(title="Matthew Companion", lifespan=lifespan)

@app.get("/")
async def root():
    """Serve the main HTML page."""
    return FileResponse("static/index.html")

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        claude_configured=bool(CLAUDE_API_KEY),
        elevenlabs_configured=bool(ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID),
        model=CLAUDE_MODEL
    )

@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Main chat endpoint: takes user message, returns Matthew's response + audio."""
    
    # Get Claude response FIRST (before saving to DB)
    # This prevents the duplicate message bug where the user message
    # would be saved to DB, then pulled back in build_context_messages(),
    # and then appended again to the messages array
    try:
        response_text = await get_claude_response(req.message)
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"Claude API error: {e.response.status_code}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Claude API error: {str(e)}")
    
    # NOW save both messages to DB atomically
    try:
        msg_id = save_message_pair(req.message, response_text)
    except Exception as e:
        # If saving fails, log but don't crash - we still have the response
        print(f"Error saving messages to DB: {e}")
        # Return a placeholder message_id
        msg_id = -1
    
    # Generate voice audio if requested
    audio_b64 = None
    if req.voice_enabled and ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID:
        try:
            audio_bytes = await text_to_speech(response_text)
            audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        except Exception as e:
            print(f"TTS error (non-fatal): {e}")
    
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

@app.get("/api/memory/messages")
async def get_messages(limit: int = 50):
    """Get recent messages."""
    messages = get_recent_messages(limit=limit)
    return messages

@app.delete("/api/memory/messages")
async def delete_messages():
    """Clear all messages."""
    clear_messages()
    return {"status": "ok"}

@app.get("/api/memory/summaries")
async def get_memory_summaries():
    """Get all conversation summaries."""
    return get_summaries()

@app.get("/api/memory/facts")
async def get_facts():
    """Get all facts."""
    return get_all_facts()

@app.post("/api/memory/facts")
async def add_fact(fact: Fact):
    """Add a new fact."""
    save_fact(fact.category, fact.fact)
    return {"status": "ok"}

@app.get("/api/settings/prompt")
async def get_prompt():
    """Get the system prompt."""
    prompt = get_setting("system_prompt") or DEFAULT_SYSTEM_PROMPT
    return PromptResponse(prompt=prompt)

@app.post("/api/settings/prompt")
async def update_prompt(update: PromptUpdate):
    """Update the system prompt."""
    set_setting("system_prompt", update.prompt)
    return {"status": "ok"}

@app.get("/api/settings/voice")
async def get_voice():
    """Get voice settings."""
    return VoiceResponse(voice_id=ELEVENLABS_VOICE_ID or "")

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

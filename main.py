"""
Matthew Companion — FastAPI Application
Hybrid LLM Architecture: Claude Sonnet 4 (persona) + Gemini 3.1 Pro (vision)
Orchestrates: prompts, memory, vision, and voice modules.
"""

import logging
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import httpx

from config import (
    OPENROUTER_API_KEY, LLM_MODEL, LLM_MAX_TOKENS,
    GEMINI_MODEL,
    PORT, MAX_SYSTEM_PROMPT_CHARS,
    MODE_RP, MODE_TEXTING, MODE_VOICE, VALID_MODES, DEFAULT_MODE,
    GOLDEN_TAGS,
)
from prompts import build_system_prompt
from memory import (
    get_db, save_message, get_recent_messages, get_message_history,
    rate_message, edit_message, get_golden_responses,
    get_memory_summaries, get_user_facts, save_user_fact,
    get_setting, save_setting, maybe_summarize_old_messages,
    clear_messages,
)
from vision import analyze_screen
from voice import text_to_speech_b64

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("matthew.app")

# ---------------------------------------------------------------------------
# App Lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize services on startup."""
    logger.info("Matthew starting up...")
    get_db()  # Initialize Firebase connection
    logger.info("Firebase connected. Matthew is ready.")
    yield
    logger.info("Matthew shutting down.")

app = FastAPI(title="Matthew Companion", version="3.0.2", lifespan=lifespan)

# Track last vision result for debugging
_last_vision_result: dict = {"status": "not_tested", "detail": ""}

# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    voice_enabled: bool = False
    image_base64: Optional[str] = None
    mode: Optional[str] = None  # "rp", "texting", "voice" — persists if set

class ChatResponse(BaseModel):
    response: str
    audio_base64: Optional[str] = None
    message_id: str
    vision_context: Optional[str] = None
    mode: str

class UserFactCreate(BaseModel):
    category: str
    fact: str

class SystemPromptUpdate(BaseModel):
    prompt: str

class RateRequest(BaseModel):
    liked: bool
    tag: Optional[str] = None

class EditRequest(BaseModel):
    content: str
    tag: Optional[str] = None

# ---------------------------------------------------------------------------
# State: Current conversation mode (persists across requests)
# ---------------------------------------------------------------------------

_current_mode: str = DEFAULT_MODE

def get_current_mode() -> str:
    return _current_mode

def set_current_mode(mode: str):
    global _current_mode
    if mode in VALID_MODES:
        _current_mode = mode

# ---------------------------------------------------------------------------
# LLM Chat Engine (OpenRouter — GLM-5)
# ---------------------------------------------------------------------------

async def call_llm(system_prompt: str, messages: list[dict]) -> str:
    """Send a request to OpenRouter (GLM-5) with proper error handling."""
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY not configured")

    # OpenRouter uses OpenAI-compatible format: system prompt is a message
    openrouter_messages = [{"role": "system", "content": system_prompt}]
    openrouter_messages.extend(messages)

    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            resp = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": LLM_MODEL,
                    "max_tokens": LLM_MAX_TOKENS,
                    "messages": openrouter_messages,
                },
            )
            resp.raise_for_status()
            data = resp.json()

            choices = data.get("choices")
            if not choices or not choices[0].get("message", {}).get("content"):
                logger.error(f"OpenRouter returned unexpected response: {data}")
                raise HTTPException(
                    status_code=502,
                    detail="LLM returned an empty response"
                )

            return choices[0]["message"]["content"]

        except httpx.HTTPStatusError as e:
            body = e.response.text[:500]
            logger.error(f"OpenRouter API HTTP {e.response.status_code}: {body}")
            raise HTTPException(
                status_code=502,
                detail=f"OpenRouter API error: {e.response.status_code}"
            )
        except httpx.TimeoutException:
            logger.error("OpenRouter API request timed out")
            raise HTTPException(status_code=504, detail="LLM API timed out")

# ---------------------------------------------------------------------------
# Message Normalization (Claude requires alternating user/assistant roles)
# ---------------------------------------------------------------------------

def _merge_consecutive_roles(messages: list[dict]) -> list[dict]:
    """
    Claude's API rejects consecutive messages from the same role.
    Merge consecutive same-role messages into one by joining with newlines.
    """
    if not messages:
        return messages
    merged = [messages[0].copy()]
    for msg in messages[1:]:
        if msg["role"] == merged[-1]["role"]:
            merged[-1]["content"] += "\n" + msg["content"]
        else:
            merged.append(msg.copy())
    return merged

# ---------------------------------------------------------------------------
# Main Chat Endpoint
# ---------------------------------------------------------------------------

@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """
    Main chat workflow:
    1. Detect mode change
    2. Vision processing (Gemini) if image provided
    3. Build system prompt with all context
    4. Call Claude for persona response
    5. Generate voice audio if enabled
    6. Trigger background memory summarization
    """
    # 1. Mode detection
    if req.mode and req.mode in VALID_MODES:
        set_current_mode(req.mode)
    # Also detect emoji mode switches in message text
    if "📱" in req.message:
        set_current_mode(MODE_TEXTING)
    elif "📺" in req.message:
        set_current_mode(MODE_VOICE)
    elif "❤️" in req.message:
        set_current_mode(MODE_RP)

    current_mode = get_current_mode()

    # Save user message
    save_message("user", req.message)

    # 2. Vision processing
    vision_report = ""
    if req.image_base64:
        logger.info(f"Vision: received image ({len(req.image_base64)} chars), sending to Gemini")
        vision_report = await analyze_screen(req.image_base64) or ""
        if vision_report:
            logger.info(f"Vision: analysis received ({len(vision_report)} chars)")
            _last_vision_result["status"] = "success"
            _last_vision_result["detail"] = vision_report[:200]
        else:
            logger.warning("Vision: Gemini returned no analysis")
            _last_vision_result["status"] = "failed"
            _last_vision_result["detail"] = "Gemini returned empty — check /api/vision-test"
    else:
        if _last_vision_result.get("status") != "success":
            _last_vision_result["status"] = "no_image_sent"

    # 3. Build system prompt with all injections (graceful fallbacks)
    golden = []
    summaries = []
    facts = []
    try:
        golden = get_golden_responses()
        logger.info(f"Golden responses for prompt: {len(golden)} items")
    except Exception as e:
        logger.error(f"Golden responses FAILED during chat: {type(e).__name__}: {e}", exc_info=True)
    try:
        summaries = get_memory_summaries()
    except Exception as e:
        logger.warning(f"Memory summaries unavailable (non-fatal): {e}")
    try:
        facts = get_user_facts()
    except Exception as e:
        logger.warning(f"User facts unavailable (non-fatal): {e}")

    system_prompt = build_system_prompt(
        mode=current_mode,
        vision_context=vision_report,
        golden_responses=golden,
        memory_summaries=summaries,
        user_facts=facts,
    )

    # 4. Get conversation history and call Claude
    # The user message was already saved above, so get_recent_messages()
    # will include it. No need to append again.
    history = get_recent_messages()

    # Claude requires messages to alternate user/assistant roles.
    # Merge consecutive same-role messages to prevent API rejection.
    history = _merge_consecutive_roles(history)

    response_text = await call_llm(system_prompt, history)

    # Save assistant response
    msg_id = save_message("assistant", response_text)

    # 5. Voice synthesis (non-fatal)
    audio_b64 = None
    if req.voice_enabled:
        try:
            audio_b64 = await text_to_speech_b64(
                response_text,
                strip_prose=(current_mode == MODE_VOICE),
            )
        except Exception as e:
            logger.error(f"TTS error (non-fatal): {e}")

    # 6. Background memory summarization (non-fatal)
    try:
        await maybe_summarize_old_messages()
    except Exception as e:
        logger.error(f"Summarization error (non-fatal): {e}", exc_info=True)

    return ChatResponse(
        response=response_text,
        audio_base64=audio_b64,
        message_id=msg_id,
        vision_context=vision_report or None,
        mode=current_mode,
    )

# ---------------------------------------------------------------------------
# Message Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/messages")
async def get_messages(limit: int = 50):
    """Get recent conversation history with full metadata."""
    return get_message_history(limit)

@app.post("/api/message/{msg_id}/rate")
async def rate(msg_id: str, req: RateRequest):
    """Like/unlike a message. Optionally tag for golden response categorization."""
    try:
        rate_message(msg_id, req.liked, req.tag)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/message/{msg_id}/edit")
async def edit(msg_id: str, req: EditRequest):
    """Edit a message (auto-likes it). Optionally tag for golden responses."""
    try:
        edit_message(msg_id, req.content, req.tag)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.delete("/api/messages")
async def delete_messages():
    """Clear all messages (keeps summaries and facts)."""
    clear_messages()
    return {"status": "cleared"}

# ---------------------------------------------------------------------------
# Memory Endpoints
# ---------------------------------------------------------------------------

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
    save_user_fact(fact.category, fact.fact)
    return {"status": "ok"}

@app.get("/api/memory/golden")
async def get_golden(tag: Optional[str] = None):
    """Get golden (liked) responses. Optionally filter by tag."""
    try:
        result = get_golden_responses(tag_filter=tag)
        logger.info(f"Golden responses returned: {len(result)} items")
        return result
    except Exception as e:
        logger.error(f"Golden responses FAILED: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")

# ---------------------------------------------------------------------------
# Settings Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/settings/prompt")
async def get_prompt():
    """Get current system prompt override (if any)."""
    custom = get_setting("system_prompt_override")
    return {"prompt": custom, "has_override": bool(custom)}

@app.post("/api/settings/prompt")
async def update_prompt(req: SystemPromptUpdate):
    """Save a system prompt override."""
    if len(req.prompt) > MAX_SYSTEM_PROMPT_CHARS:
        raise HTTPException(
            400,
            f"Prompt too long ({len(req.prompt)} chars, max {MAX_SYSTEM_PROMPT_CHARS})"
        )
    save_setting("system_prompt_override", req.prompt)
    return {"status": "ok", "char_count": len(req.prompt)}

@app.get("/api/settings/voice")
async def get_voice_settings():
    """Get current voice configuration status."""
    from config import FISH_AUDIO_API_KEY, FISH_AUDIO_VOICE_ID
    return {
        "configured": bool(FISH_AUDIO_API_KEY and FISH_AUDIO_VOICE_ID),
        "provider": "fish_audio",
    }

@app.get("/api/settings/mode")
async def get_mode():
    """Get current conversation mode."""
    return {"mode": get_current_mode()}

@app.post("/api/settings/mode")
async def set_mode(mode: str = Body(..., embed=True)):
    """Set conversation mode."""
    if mode not in VALID_MODES:
        raise HTTPException(400, f"Invalid mode. Use: {VALID_MODES}")
    set_current_mode(mode)
    return {"mode": get_current_mode()}

@app.get("/api/settings/tags")
async def get_tags():
    """Get available golden response tags."""
    return {"tags": list(GOLDEN_TAGS)}

# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    """Health check endpoint for Railway/Cloud Run."""
    from config import GEMINI_API_KEY, FISH_AUDIO_API_KEY, FISH_AUDIO_VOICE_ID
    return {
        "status": "ok",
        "version": "3.0.1",
        "llm_configured": bool(OPENROUTER_API_KEY),
        "llm_model": LLM_MODEL,
        "gemini_configured": bool(GEMINI_API_KEY),
        "gemini_model": GEMINI_MODEL,
        "fish_audio_configured": bool(FISH_AUDIO_API_KEY and FISH_AUDIO_VOICE_ID),
        "mode": get_current_mode(),
    }


@app.get("/api/vision-test")
async def vision_test():
    """
    Diagnostic: test Gemini API connectivity with text-only ping,
    then report what model and key prefix are in use.
    """
    from config import GEMINI_API_KEY, GEMINI_MODEL

    if not GEMINI_API_KEY:
        return {"error": "GEMINI_API_KEY not set"}

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )

    payload = {
        "contents": [{"parts": [{"text": "Say 'vision ready' and nothing else."}]}],
        "generationConfig": {"maxOutputTokens": 20, "temperature": 0.0},
    }

    try:
        import httpx
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload)
            return {
                "status_code": resp.status_code,
                "gemini_model": GEMINI_MODEL,
                "key_prefix": GEMINI_API_KEY[:8] + "...",
                "response_body": resp.json(),
            }
    except Exception as e:
        return {"error": str(e), "gemini_model": GEMINI_MODEL}


@app.get("/api/vision-last")
async def vision_last():
    """Returns the result of the last screen share vision attempt."""
    return _last_vision_result


# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def serve_frontend():
    """Serve the chat UI."""
    return HTMLResponse(Path("static/index.html").read_text())


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)

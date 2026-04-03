"""
Matthew Companion — FastAPI Application
Hybrid LLM Architecture: Z ai GLM-5 (persona) + Gemini 3.1 Pro (vision)
Orchestrates: prompts, memory, vision, and voice modules.
"""

import logging
import asyncio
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

    # Cache the frontend HTML to avoid synchronous I/O in the request path
    index_path = Path("static/index.html")
    if index_path.exists():
        app.state.index_html = index_path.read_text()
        logger.info("Frontend HTML cached.")
    else:
        logger.warning("static/index.html not found, caching skipped.")
        app.state.index_html = "<h1>Frontend not found</h1>"

    logger.info("Firebase connected. Matthew is ready.")
    yield
    logger.info("Matthew shutting down.")

app = FastAPI(title="Matthew Companion", version="2.0.0", lifespan=lifespan)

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
# Message Normalization (OpenRouter/GLM-5 structure rules)
# ---------------------------------------------------------------------------

def _merge_consecutive_roles(messages: list[dict]) -> list[dict]:
    """
    Some LLM APIs reject consecutive messages from the same role.
    Merge consecutive same-role messages into one by joining with newlines.
    Uses list joining for performance efficiency over string concatenation.
    """
    if not messages:
        return messages

    merged = []
    # Tracks content chunks separately for the current role group to avoid
    # quadratic complexity from repeated string concatenation.
    chunks = [messages[0]["content"]]
    merged.append(messages[0].copy())

    for msg in messages[1:]:
        if msg["role"] == merged[-1]["role"]:
            chunks.append(msg["content"])
        else:
            # Finalize the previous same-role group by joining its content.
            if len(chunks) > 1:
                merged[-1]["content"] = "\n".join(chunks)

            chunks = [msg["content"]]
            merged.append(msg.copy())

    # Finalize the last group in the message list.
    if len(chunks) > 1:
        merged[-1]["content"] = "\n".join(chunks)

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
    4. Call OpenRouter/GLM-5 for persona response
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
    # Save user message (run sync DB call in thread to avoid blocking event loop)
    await asyncio.to_thread(save_message, "user", req.message)

    # 2. Vision processing
    vision_report = ""
    if req.image_base64:
        logger.info(f"Vision: received image ({len(req.image_base64)} chars), sending to Gemini")
        vision_report = await analyze_screen(req.image_base64) or ""
        if vision_report:
            logger.info(f"Vision: analysis received ({len(vision_report)} chars)")
        else:
            logger.warning("Vision: Gemini returned no analysis")

    # 3. Build system prompt with all injections (graceful fallbacks)
    golden_task = asyncio.to_thread(get_golden_responses)
    summaries_task = asyncio.to_thread(get_memory_summaries)
    facts_task = asyncio.to_thread(get_user_facts)
    setting_task = asyncio.to_thread(get_setting, "system_prompt_override")

    golden_res, summaries_res, facts_res, setting_res = await asyncio.gather(
        golden_task, summaries_task, facts_task, setting_task, return_exceptions=True
    )

    golden = []
    if isinstance(golden_res, Exception):
        logger.error(f"Golden responses FAILED during chat: {type(golden_res).__name__}: {golden_res}", exc_info=golden_res)
    else:
        golden = golden_res
        logger.info(f"Golden responses for prompt: {len(golden)} items")

    summaries = []
    if isinstance(summaries_res, Exception):
        logger.warning(f"Memory summaries unavailable (non-fatal): {summaries_res}")
    else:
        summaries = summaries_res

    facts = []

    def _get_golden_safe():
        try:
            res = get_golden_responses()
            logger.info(f"Golden responses for prompt: {len(res)} items")
            return res
        except Exception as e:
            logger.error(f"Golden responses FAILED during chat: {type(e).__name__}: {e}", exc_info=True)
            return []

    def _get_summaries_safe():
    # Run independent database fetches concurrently to minimize latency
    async def fetch_golden():
        try:
            res = await asyncio.to_thread(get_golden_responses)
    def fetch_golden():
        try:
            g = get_golden_responses()
            logger.info(f"Golden responses for prompt: {len(g)} items")
            return g
            res = get_golden_responses()
            logger.info(f"Golden responses for prompt: {len(res)} items")
            return res
        except Exception as e:
            logger.error(f"Golden responses FAILED during chat: {type(e).__name__}: {e}", exc_info=True)
            return []

    async def fetch_summaries():
        try:
            return await asyncio.to_thread(get_memory_summaries)
        except Exception as e:
            logger.warning(f"Memory summaries unavailable (non-fatal): {e}")
            return []

    async def fetch_facts():
        try:
            return await asyncio.to_thread(get_user_facts)

    def fetch_summaries():
        try:
            return get_memory_summaries()
        except Exception as e:
            logger.warning(f"Memory summaries unavailable (non-fatal): {e}")
            return []

    def _get_facts_safe():
    def fetch_facts():
        try:
            return get_user_facts()
        except Exception as e:
            logger.warning(f"User facts unavailable (non-fatal): {e}")
            return []

    # Run DB queries concurrently
    golden, summaries, facts, custom_override = await asyncio.gather(
        asyncio.to_thread(_get_golden_safe),
        asyncio.to_thread(_get_summaries_safe),
        asyncio.to_thread(_get_facts_safe),
    golden, summaries, facts, custom_override = await asyncio.gather(
        fetch_golden(),
        fetch_summaries(),
        fetch_facts(),
    def fetch_setting():
        return get_setting("system_prompt_override")

    # Fetch context concurrently in threadpool to reduce response latency
    golden, summaries, facts, custom_override = await asyncio.gather(
        asyncio.to_thread(fetch_golden),
        asyncio.to_thread(fetch_summaries),
        asyncio.to_thread(fetch_facts),
        asyncio.to_thread(fetch_setting)
        asyncio.to_thread(get_setting, "system_prompt_override")
    )

    system_prompt = build_system_prompt(
        mode=current_mode,
        vision_context=vision_report,
        golden_responses=golden,
        memory_summaries=summaries,
        user_facts=facts,
        custom_override=custom_override,
    )

    # 4. Get conversation history and call OpenRouter/GLM-5
    # The user message was already saved above, so get_recent_messages()
    # will include it. No need to append again.
    # Run sync DB call in thread to avoid blocking event loop
    history = await asyncio.to_thread(get_recent_messages)

    # Inject the vision report directly into the user's latest message
    # to bypass the LLM's base directive blindness
    if vision_report and history and history[-1]["role"] == "user":
        history[-1]["content"] += f"\n\n[SYSTEM NOTE (EXTERNAL VISION MODULE): You can see her screen right now. It shows: {vision_report}]"

    # Claude requires messages to alternate user/assistant roles.
    # Merge consecutive same-role messages to prevent API rejection.
    history = _merge_consecutive_roles(history)

    response_text = await call_llm(system_prompt, history)

    # Save assistant response
    # Save assistant response (run sync DB call in thread to avoid blocking event loop)
    msg_id = await asyncio.to_thread(save_message, "assistant", response_text)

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
def get_messages(limit: int = 50):
    """Get recent conversation history with full metadata."""
    return get_message_history(limit)

@app.post("/api/message/{msg_id}/rate")
def rate(msg_id: str, req: RateRequest):
    """Like/unlike a message. Optionally tag for golden response categorization."""
    try:
        rate_message(msg_id, req.liked, req.tag)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/message/{msg_id}/edit")
def edit(msg_id: str, req: EditRequest):
    """Edit a message (auto-likes it). Optionally tag for golden responses."""
    try:
        edit_message(msg_id, req.content, req.tag)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.delete("/api/messages")
def delete_messages():
    """Clear all messages (keeps summaries and facts)."""
    # Changed from await asyncio.to_thread to synchronous call since route is now def
    clear_messages()
    return {"status": "cleared"}

# ---------------------------------------------------------------------------
# Memory Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/memory/summaries")
def get_summaries():
    """Get memory summaries."""
    return get_memory_summaries(limit=20)

@app.get("/api/memory/facts")
def get_facts():
    """Get stored user facts."""
    return get_user_facts()

@app.post("/api/memory/facts")
def add_fact(fact: UserFactCreate):
    """Manually add a user fact."""
    save_user_fact(fact.category, fact.fact)
    return {"status": "ok"}

@app.get("/api/memory/golden")
def get_golden(tag: Optional[str] = None):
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
def get_prompt():
    """Get current system prompt override (if any)."""
    custom = get_setting("system_prompt_override")
    return {"prompt": custom, "has_override": bool(custom)}

@app.post("/api/settings/prompt")
def update_prompt(req: SystemPromptUpdate):
    """Save a system prompt override."""
    if len(req.prompt) > MAX_SYSTEM_PROMPT_CHARS:
        raise HTTPException(
            400,
            f"Prompt too long ({len(req.prompt)} chars, max {MAX_SYSTEM_PROMPT_CHARS})"
        )
    save_setting("system_prompt_override", req.prompt)
    return {"status": "ok", "char_count": len(req.prompt)}

@app.get("/api/settings/voice")
def get_voice_settings():
    """Get current voice configuration status."""
    from config import FISH_AUDIO_API_KEY, FISH_AUDIO_VOICE_ID
    return {
        "configured": bool(FISH_AUDIO_API_KEY and FISH_AUDIO_VOICE_ID),
        "provider": "fish_audio",
    }

@app.get("/api/settings/mode")
def get_mode():
    """Get current conversation mode."""
    return {"mode": get_current_mode()}

@app.post("/api/settings/mode")
def set_mode(mode: str = Body(..., embed=True)):
    """Set conversation mode."""
    if mode not in VALID_MODES:
        raise HTTPException(400, f"Invalid mode. Use: {VALID_MODES}")
    set_current_mode(mode)
    return {"mode": get_current_mode()}

@app.get("/api/settings/tags")
def get_tags():
    """Get available golden response tags."""
    return {"tags": list(GOLDEN_TAGS)}

# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    """Health check endpoint for Railway/Cloud Run."""
    from config import GEMINI_API_KEY, FISH_AUDIO_API_KEY, FISH_AUDIO_VOICE_ID
    return {
        "status": "ok",
        "version": "3.0.0",
        "llm_configured": bool(OPENROUTER_API_KEY),
        "llm_model": LLM_MODEL,
        "gemini_configured": bool(GEMINI_API_KEY),
        "fish_audio_configured": bool(FISH_AUDIO_API_KEY and FISH_AUDIO_VOICE_ID),
        "mode": get_current_mode(),
    }

# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def serve_frontend():
    """Serve the chat UI from cache."""
    return HTMLResponse(app.state.index_html)


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)

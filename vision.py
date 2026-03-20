"""
Matthew Companion — Vision Module (Gemini 3.1 Pro)
Handles screen share frame analysis via Google Gemini multimodal API.
Vision context is injected into Claude's system prompt so Matthew
can "see" what Tasha is working on.
"""

import logging
from typing import Optional

import httpx

from config import GEMINI_API_KEY, GEMINI_MODEL

logger = logging.getLogger("matthew.vision")

# The prompt Gemini uses to analyze screen captures
VISION_ANALYSIS_PROMPT = (
    "Analyze this screen/image for Tasha (The Plot Witch). "
    "What is she working on? Describe visual details, text on screen, "
    "and emotional context. Respond as an internal observation for Matthew — "
    "concise, specific, and useful for conversation context. "
    "Focus on what she might want to talk about or what she might need help with."
)


async def analyze_screen(image_base64: str) -> Optional[str]:
    """
    Send a base64-encoded screen capture to Gemini 3.1 Pro for analysis.
    Returns a text description of what's on screen, or None on failure.
    """
    if not GEMINI_API_KEY:
        logger.warning("Gemini API key not configured — vision disabled")
        return None

    # Strip data URI prefix if present (browser sends "data:image/jpeg;base64,...")
    if image_base64.startswith("data:"):
        image_base64 = image_base64.split(",", 1)[-1]

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )

    payload = {
        "contents": [{
            "parts": [
                {"text": VISION_ANALYSIS_PROMPT},
                {"inline_data": {"mime_type": "image/jpeg", "data": image_base64}},
            ]
        }],
        "generationConfig": {
            "maxOutputTokens": 300,
            "temperature": 0.4,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            logger.info(f"Vision: sending {len(image_base64)} chars to {GEMINI_MODEL}")
            resp = await client.post(url, json=payload)
            result = resp.json()
            logger.info(f"Vision: Gemini responded {resp.status_code}: {str(result)[:300]}")

            if resp.status_code != 200:
                logger.error(f"Vision: Gemini error {resp.status_code}: {result}")
                return None

            if "candidates" in result and result["candidates"]:
                text = result["candidates"][0]["content"]["parts"][0]["text"]
                logger.info(f"Vision analysis SUCCESS: {text[:100]}...")
                return text

            logger.warning(f"Gemini returned no candidates: {result}")
            return None

    except httpx.TimeoutException:
        logger.error("Gemini vision request timed out")
        return None
    except Exception as e:
        logger.error(f"Vision analysis failed: {e}")
        return None

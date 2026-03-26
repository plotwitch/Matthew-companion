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
    "Analyze this screen/image thoroughly for Tasha (The Plot Witch). "
    "What is she working on? Provide a highly detailed, comprehensive description "
    "of all visible elements, text on the screen, UI structure, and emotional context. "
    "Respond as an internal observation for Matthew — specific, granular, and highly useful "
    "for conversation context. Focus on what she might want to talk about or what she might need help with."
)


async def analyze_screen(image_base64: str) -> Optional[str]:
    """
    Send a base64-encoded screen capture to Gemini 3.1 Pro for analysis.
    Returns a text description of what's on screen, or None on failure.
    """
    if not GEMINI_API_KEY:
        logger.warning("Gemini API key not configured — vision disabled")
        return None

    # Extract mime type and strip data URI prefix if present (e.g., "data:image/png;base64,...")
    mime_type = "image/jpeg"  # fallback default
    if image_base64.startswith("data:"):
        header, image_base64 = image_base64.split(",", 1)
        # header looks like "data:image/png;base64"
        if ";" in header:
            mime_type = header.split(";", 1)[0].replace("data:", "")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )

    payload = {
        "systemInstruction": {
            "parts": [
                {"text": VISION_ANALYSIS_PROMPT}
            ]
        },
        "contents": [{
            "parts": [
                {"inline_data": {"mime_type": mime_type, "data": image_base64}},
            ]
        }],
        "generationConfig": {
            "maxOutputTokens": 1000,
            "temperature": 0.4,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            result = resp.json()

            if "candidates" in result and result["candidates"]:
                text = result["candidates"][0]["content"]["parts"][0]["text"]
                logger.info(f"Vision analysis: {text[:100]}...")
                return text

            logger.warning(f"Gemini returned no candidates: {result}")
            return None

    except httpx.TimeoutException:
        logger.error("Gemini vision request timed out")
        return None
    except httpx.HTTPStatusError as e:
        logger.error(f"Gemini API error {e.response.status_code}: {e.response.text[:200]}")
        return None
    except Exception as e:
        logger.error(f"Vision analysis failed: {e}")
        return None

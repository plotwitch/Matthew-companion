"""
Matthew Companion — Voice Module (Fish Audio TTS)
Handles text-to-speech conversion using Fish Audio SDK.
"""

import asyncio
import base64
import logging
import re
from typing import Optional

from config import FISH_AUDIO_API_KEY, FISH_AUDIO_VOICE_ID

logger = logging.getLogger("matthew.voice")


def strip_narration(text: str) -> str:
    """
    Strip prose narration from Matthew's response for voice output.
    Keeps only dialogue and direct speech.
    """
    # Remove anything between asterisks (action text some models produce)
    text = re.sub(r'\*[^*]+\*', '', text)
    # Collapse multiple whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _sync_tts(voice_text: str) -> Optional[bytes]:
    """Synchronous Fish Audio TTS call (run in thread for async compat)."""
    from fishaudio import FishAudio
    from fishaudio.utils import save
    import tempfile
    import os

    client = FishAudio(api_key=FISH_AUDIO_API_KEY)
    audio = client.tts.convert(
        text=voice_text,
        reference_id=FISH_AUDIO_VOICE_ID,
    )

    # Fish Audio returns an iterator/bytes — save to unique temp file then read
    fd, tmp_path = tempfile.mkstemp(suffix=".mp3", prefix="matthew_tts_")
    os.close(fd)
    try:
        save(audio, tmp_path)
        with open(tmp_path, "rb") as f:
            audio_bytes = f.read()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    return audio_bytes


async def text_to_speech(
    text: str,
    strip_prose: bool = True,
) -> Optional[bytes]:
    """
    Convert text to speech via Fish Audio.
    Returns raw audio bytes (mp3), or None if voice is not configured.
    """
    if not FISH_AUDIO_API_KEY or not FISH_AUDIO_VOICE_ID:
        logger.info("Fish Audio not configured — skipping TTS")
        return None

    # Clean text for voice output
    voice_text = strip_narration(text) if strip_prose else text
    if not voice_text:
        logger.warning("No text remaining after narration strip — skipping TTS")
        return None

    max_retries = 3
    for attempt in range(max_retries):
        try:
            # Run sync SDK call in a thread to avoid blocking the event loop
            audio_bytes = await asyncio.to_thread(_sync_tts, voice_text)
            if audio_bytes:
                logger.info(f"TTS generated: {len(audio_bytes)} bytes for {len(voice_text)} chars")
                return audio_bytes
            logger.warning(f"TTS returned empty audio (attempt {attempt + 1}/{max_retries})")
        except Exception as e:
            logger.error(f"Fish Audio TTS attempt {attempt + 1}/{max_retries} failed: {e}", exc_info=True)
        # Exponential backoff: 1s, 2s
        if attempt < max_retries - 1:
            await asyncio.sleep(2 ** attempt)

    logger.error("Fish Audio TTS failed after all retries")
    return None


async def text_to_speech_b64(
    text: str,
    strip_prose: bool = True,
) -> Optional[str]:
    """Convenience: returns base64-encoded audio string, or None."""
    audio_bytes = await text_to_speech(text, strip_prose)
    if audio_bytes:
        return base64.b64encode(audio_bytes).decode("utf-8")
    return None

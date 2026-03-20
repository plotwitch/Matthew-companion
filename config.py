"""
Matthew Companion — Configuration & Constants
Centralized config loaded from environment variables.
"""

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# OpenRouter — Primary Persona Engine (GLM-5)
# ---------------------------------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "z-ai/glm-5")
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "4096"))

# ---------------------------------------------------------------------------
# Gemini — Multimodal Vision Engine
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-pro-preview")

# ---------------------------------------------------------------------------
# Fish Audio — Voice Synthesis
# ---------------------------------------------------------------------------
FISH_AUDIO_API_KEY = os.getenv("FISH_AUDIO_API_KEY", "")
FISH_AUDIO_VOICE_ID = os.getenv("FISH_AUDIO_VOICE_ID", "")

# ---------------------------------------------------------------------------
# Firebase / Firestore
# ---------------------------------------------------------------------------
FIREBASE_SERVICE_ACCOUNT_PATH = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH", "")
FIREBASE_SERVICE_ACCOUNT_JSON = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "")

# ---------------------------------------------------------------------------
# Memory Settings
# ---------------------------------------------------------------------------
MAX_RECENT_MESSAGES = int(os.getenv("MAX_RECENT_MESSAGES", "40"))
SUMMARY_THRESHOLD = int(os.getenv("SUMMARY_THRESHOLD", "45"))
GOLDEN_RESPONSE_LIMIT = int(os.getenv("GOLDEN_RESPONSE_LIMIT", "5"))
MAX_SYSTEM_PROMPT_CHARS = 12000

# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------
PORT = int(os.getenv("PORT", "8080"))

# ---------------------------------------------------------------------------
# Conversation Mode Constants
# ---------------------------------------------------------------------------
MODE_RP = "rp"          # ❤️ Default — speech in quotes, action/description in plain text
MODE_TEXTING = "texting" # 📱 Zero narration, 1-5 emojis
MODE_VOICE = "voice"     # 📺 Zero narration, succinct

VALID_MODES = {MODE_RP, MODE_TEXTING, MODE_VOICE}
DEFAULT_MODE = MODE_RP

# Golden response category tags
GOLDEN_TAGS = {"grounding", "humor", "pushback", "daily", "intimate", "general"}

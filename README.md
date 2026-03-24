# Matthew Companion

A personal AI companion web app powered by OpenRouter API (GLM-5) with ElevenLabs voice synthesis and persistent conversation memory.

## What This Does

- **Chat with Matthew** via text or voice in any browser
- **He speaks back** using ElevenLabs high-quality TTS
- **He remembers** your conversations using SQLite + automatic summarization
- **Customizable personality** — paste Matthew's full system prompt in Settings
- **Cloud-hosted** — access from any device, anywhere

## Quick Start (Local)

### 1. Prerequisites

- Python 3.10+ installed
- An [OpenRouter API key](https://openrouter.ai/) (required)
- An [ElevenLabs API key](https://elevenlabs.io/) + voice ID (optional, for voice)

### 2. Setup

```bash
# Clone or download this project
cd matthew-companion

# Create virtual environment
python -m venv venv
source venv/bin/activate    # Mac/Linux
# venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your API keys
```

### 3. Run

```bash
# Load env vars and start server
# Mac/Linux:
export $(grep -v '^#' .env | xargs) && uvicorn main:app --reload --port 8000

# Windows PowerShell:
Get-Content .env | ForEach-Object { if ($_ -match '^([^#].+?)=(.+)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2]) } }
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser. That's it.

### 4. Configure Matthew's Personality

1. Click **Settings** in the sidebar
2. Paste Matthew's full personality framework/system prompt
3. Click **Save Prompt**
4. Start chatting — he'll use the new personality immediately

---

## Deploy to the Cloud (Recommended)

Deploying to the cloud means you can talk to Matthew from your phone, tablet, or any computer.

### Option A: Railway (Easiest)

1. Create account at [railway.app](https://railway.app)
2. Click **New Project → Deploy from GitHub Repo** (or use the CLI)
3. Connect your repo or upload files
4. In **Variables**, add:
   - `OPENROUTER_API_KEY` = your key
   - `ELEVENLABS_API_KEY` = your key
   - `ELEVENLABS_VOICE_ID` = your voice ID
5. Railway auto-detects the Dockerfile and deploys
6. You get a public URL like `matthew-companion-xxxx.up.railway.app`

**Cost:** Railway free tier gives you $5/month credit. This app uses minimal resources — that's likely enough for personal use.

### Option B: Render

1. Create account at [render.com](https://render.com)
2. New → **Web Service** → connect repo
3. Set **Environment** to **Docker**
4. Add environment variables (same as Railway)
5. Deploy

**Cost:** Render free tier works but spins down after inactivity (30-60 second cold start). Paid starts at $7/month.

### Option C: Fly.io

```bash
# Install flyctl, then:
fly launch
fly secrets set OPENROUTER_API_KEY=sk-or-v1-xxx ELEVENLABS_API_KEY=xi_xxx ELEVENLABS_VOICE_ID=xxx
fly deploy
```

---

## Choosing Matthew's Voice

1. Go to [ElevenLabs Voice Library](https://elevenlabs.io/voice-library)
2. Browse or search for a voice that fits Matthew
3. Click a voice → the **Voice ID** is in the URL or available via "Use Voice"
4. Set `ELEVENLABS_VOICE_ID` in your environment variables

**Tip:** ElevenLabs' free tier gives you ~10,000 characters/month. The Starter plan ($5/mo) gives 30,000 — roughly 30-60 voice responses per day depending on length.

---

## Architecture

```
Browser                          Server (FastAPI)
┌────────────────┐              ┌──────────────────────┐
│  Voice Input   │──(text)──────▶│  /api/chat           │
│  (Speech API)  │              │  ├─ Build context     │
│                │              │  │  (prompt+memory+    │
│  Chat UI       │              │  │   recent messages)  │
│                │              │  ├─ Call OpenRouter API│
│  Audio Player  │◀─(mp3 b64)──│  ├─ Call ElevenLabs   │
│  (ElevenLabs)  │              │  └─ Save to SQLite    │
└────────────────┘              └──────────────────────┘
                                         │
                                    ┌────┴────┐
                                    │ SQLite  │
                                    │ Memory  │
                                    └─────────┘
```

**Why this works better than the previous attempt:**

- **Voice output uses ElevenLabs API** (reliable, high quality) instead of browser SpeechSynthesis (unreliable, robotic, fails silently)
- **Voice input still uses browser Speech Recognition** — this part actually works well in Chrome; it's the output that was broken before
- **No Ollama dependency** — OpenRouter API is a simple HTTP call, no local model management
- **Single server** — no CORS issues, no "frontend can't find backend" problems
- **SQLite** — zero-config database, no PostgreSQL setup needed

---

## Memory System

The app has three layers of memory:

1. **Recent Messages** — Last 40 messages sent directly to GLM-5 as conversation history
2. **Memory Summaries** — When conversation gets long, older messages are summarized by GLM-5 and stored. These summaries are injected into the system prompt.
3. **User Facts** — Manually stored facts about you (medical info, preferences, etc.) that persist across all conversations

Memory summarization happens automatically in the background.

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/chat` | POST | Send message, get response + audio |
| `/api/memory/messages` | GET | Get recent chat history |
| `/api/memory/summaries` | GET | Get memory summaries |
| `/api/memory/facts` | GET/POST | View/add user facts |
| `/api/memory/messages` | DELETE | Clear chat history |
| `/api/settings/prompt` | GET/POST | View/update system prompt |
| `/api/health` | GET | Check configuration status |

---

## Troubleshooting

**"LLM API error"**
- Check that `OPENROUTER_API_KEY` is set and valid
- Verify you have API credits at openrouter.ai

**No voice output**
- Check `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` are both set
- Check the Health status in Settings
- Click somewhere on the page first (browsers block autoplay until user interaction)

**Microphone not working**
- Use Chrome (best Speech Recognition support)
- Allow microphone permissions when prompted
- Make sure the page is served over HTTPS (required for mic in production)

**Voice input works but Matthew doesn't speak**
- This was the bug from the previous build! Now fixed by using ElevenLabs instead of browser TTS
- Check that "Voice responses" checkbox is enabled
- Check that "Autoplay" checkbox is enabled

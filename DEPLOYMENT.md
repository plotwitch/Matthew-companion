# Deployment Guide

## Overview
Matthew Companion is a FastAPI-based AI chat application with Claude AI and ElevenLabs TTS integration.

## Fixed Issues

### 1. Duplicate Message Bug (RESOLVED)
**Problem**: Messages were being sent to Claude's API twice, causing incorrect conversation history.

**Root Cause**: The user message was saved to DB first, then `build_context_messages()` would retrieve it, and `get_claude_response()` would append it again.

**Solution**: Modified `/api/chat` endpoint to:
1. Call `get_claude_response()` FIRST (before saving to DB)
2. Save both user and assistant messages atomically after receiving response
3. Use transaction to ensure both messages are saved or neither (conversation integrity)

### 2. Deployment Crashes (RESOLVED)
**Problems**:
- Incomplete main.py (was just a stub)
- Database files in version control
- Missing environment variable configuration

**Solutions**:
- Created complete 457-line FastAPI application
- Updated .gitignore to exclude *.db and .env files
- Added .env.example for configuration reference
- Modernized to use FastAPI lifespan events

## Requirements

### System Requirements
- Python 3.12+
- SQLite3 (included with Python)

### Python Dependencies (see requirements.txt)
```
fastapi==0.115.6
uvicorn[standard]==0.34.0
httpx==0.28.1
pydantic==2.10.4
python-dotenv==1.0.1
```

## Environment Variables

Create a `.env` file in the project root:

```env
# Required for chat functionality
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# Optional for text-to-speech
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
ELEVENLABS_VOICE_ID=your_voice_id_here

# Optional configurations
CLAUDE_MODEL=claude-3-5-sonnet-20241022
DB_PATH=matthew_memory.db
```

## Local Development

### Setup
```bash
# Install dependencies
pip install -r requirements.txt

# Create .env file (copy from .env.example)
cp .env.example .env
# Edit .env and add your API keys

# Run the server
uvicorn main:app --reload --port 8000
```

### Running Tests
```bash
# Install test dependencies
pip install pytest pytest-asyncio

# Run all tests
pytest test_main.py -v

# Run specific test
pytest test_main.py::test_chat_endpoint_message_order -v
```

## Deployment Options

### Option 1: Heroku/Railway (Recommended)
The application is configured with `Procfile`:
```
web: uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

**Railway Deployment Steps**:
1. Connect your GitHub repository
2. Set environment variables in Railway dashboard:
   - `ANTHROPIC_API_KEY`
   - `ELEVENLABS_API_KEY` (optional)
   - `ELEVENLABS_VOICE_ID` (optional)
   - `DB_PATH=/data/matthew_memory.db`
3. Railway will automatically deploy on push

### Option 2: Docker
The application includes a `Dockerfile`:

```bash
# Build
docker build -t matthew-companion .

# Run
docker run -p 8000:8000 \
  -e ANTHROPIC_API_KEY=your_key \
  -e ELEVENLABS_API_KEY=your_key \
  -e ELEVENLABS_VOICE_ID=your_voice_id \
  -v /path/to/data:/data \
  matthew-companion
```

### Option 3: Traditional Server
```bash
# Install system dependencies
sudo apt update
sudo apt install python3 python3-pip

# Clone and setup
git clone https://github.com/plotwitch/Matthew-companion.git
cd Matthew-companion
pip3 install -r requirements.txt

# Create .env file
nano .env  # Add your API keys

# Run with systemd or supervisor
uvicorn main:app --host 0.0.0.0 --port 8000
```

## API Endpoints

### Core Endpoints
- `GET /` - Serves the web interface
- `POST /api/chat` - Main chat endpoint (with duplicate bug fix)
- `GET /api/health` - Health check

### Memory Management
- `GET /api/memory/messages?limit=50` - Get recent messages
- `DELETE /api/memory/messages` - Clear message history
- `GET /api/memory/summaries` - Get conversation summaries
- `GET /api/memory/facts` - Get stored facts
- `POST /api/memory/facts` - Add a new fact

### Settings
- `GET /api/settings/prompt` - Get system prompt
- `POST /api/settings/prompt` - Update system prompt
- `GET /api/settings/voice` - Get voice settings

## Database

The application uses SQLite with automatic initialization on startup.

**Tables**:
- `messages` - Conversation history
- `facts` - Learned facts about the user
- `summaries` - Conversation summaries
- `settings` - Application settings

**Location**:
- Local: `matthew_memory.db` (in project root)
- Docker: `/data/matthew_memory.db`

## Security

✅ **CodeQL Security Scan**: Passed with 0 vulnerabilities

**Best Practices**:
- Never commit `.env` file or `*.db` files
- Use environment variables for all secrets
- Keep API keys secure and rotate regularly
- Use HTTPS in production
- Consider adding rate limiting for production use

## Troubleshooting

### Issue: "Claude API key not configured"
- Check that `ANTHROPIC_API_KEY` is set in `.env`
- Verify the API key is valid
- Check `/api/health` endpoint

### Issue: "Address already in use"
- Change the port: `uvicorn main:app --port 8001`
- Kill existing process: `pkill -f uvicorn`

### Issue: Database errors
- Delete `matthew_memory.db` to reset (will lose data)
- Check file permissions
- Ensure DB_PATH directory is writable

### Issue: Static files not loading
- Verify `static/` directory exists
- Check file permissions
- Ensure FastAPI is mounting static files correctly

## Testing the Fix

To verify the duplicate message bug is fixed:

```bash
# Run the specific test
pytest test_main.py::test_chat_endpoint_message_order -v

# Or test manually:
# 1. Start the server
uvicorn main:app --port 8000

# 2. Send a chat message
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello", "voice_enabled": false}'

# 3. Check message count in database
sqlite3 matthew_memory.db "SELECT COUNT(*) FROM messages WHERE role='user' AND content='Hello';"
# Should return: 1 (not 2)
```

## Support

For issues or questions:
- Check the test suite: `pytest test_main.py -v`
- Review logs for error messages
- Verify environment variables are set correctly
- Check the health endpoint: `curl http://localhost:8000/api/health`

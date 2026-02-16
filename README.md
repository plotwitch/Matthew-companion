# Matthew-companion

A thoughtful AI companion powered by Claude AI with voice capabilities and persistent memory.

## 🎯 Overview

Matthew Companion is a FastAPI-based AI chat application featuring:
- 💬 Natural conversations with Claude AI
- 🎤 Text-to-speech using ElevenLabs
- 🧠 Persistent memory (conversation history, facts, summaries)
- 🎨 Beautiful dark-themed web interface
- 🔒 Secure and private (self-hosted)

## 🚀 Quick Start

### Prerequisites
- Python 3.12+
- Anthropic API key (for Claude)
- ElevenLabs API key (optional, for voice)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/plotwitch/Matthew-companion.git
cd Matthew-companion
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment:
```bash
cp .env.example .env
# Edit .env and add your API keys
```

4. Run the application:
```bash
uvicorn main:app --reload --port 8000
```

5. Open http://localhost:8000 in your browser

## 📖 Documentation

- **[Deployment Guide](DEPLOYMENT.md)** - Detailed deployment instructions for various platforms
- **[API Documentation](DEPLOYMENT.md#api-endpoints)** - Complete API reference
- **[Testing Guide](DEPLOYMENT.md#running-tests)** - How to run tests

## ✨ Recent Fixes

### v1.1.0 - Duplicate Message Bug Fix
- ✅ Fixed critical bug where messages were sent to Claude twice
- ✅ Added atomic transaction for message saving
- ✅ Improved conversation history integrity
- ✅ Added comprehensive test suite
- ✅ Modernized FastAPI with lifespan events

See [DEPLOYMENT.md](DEPLOYMENT.md) for detailed information about the fixes.

## 🎨 Features

### Chat Interface
- Real-time conversation with Claude AI
- Message history persistence
- Voice synthesis (optional)
- Clean, modern UI

### Memory System
- Conversation summaries
- Fact storage (remembers important details)
- Context-aware responses
- Memory management tools

### API Endpoints
- Chat endpoint with proper message ordering
- Memory management (messages, facts, summaries)
- Settings management
- Health monitoring

## 🧪 Testing

```bash
# Install test dependencies
pip install pytest pytest-asyncio

# Run all tests
pytest test_main.py -v

# Run specific test
pytest test_main.py::test_chat_endpoint_message_order -v
```

## 🐳 Deployment

### Railway (Recommended)
1. Connect your GitHub repository to Railway
2. Set environment variables
3. Deploy automatically

### Docker
```bash
docker build -t matthew-companion .
docker run -p 8000:8000 \
  -e ANTHROPIC_API_KEY=your_key \
  matthew-companion
```

### Heroku
The included `Procfile` enables easy Heroku deployment.

See [DEPLOYMENT.md](DEPLOYMENT.md) for complete deployment instructions.

## 🔒 Security

- ✅ CodeQL security scan passed (0 vulnerabilities)
- 🔐 API keys stored in environment variables
- 🗄️ SQLite database for local data storage
- 🚫 Sensitive files excluded from version control

## 🤝 Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## 📝 License

This project is provided as-is for personal use.

## 🙏 Acknowledgments

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- Powered by [Claude AI](https://www.anthropic.com/)
- Voice by [ElevenLabs](https://elevenlabs.io/)

## 📧 Support

For issues, questions, or deployment help, see [DEPLOYMENT.md](DEPLOYMENT.md#troubleshooting).
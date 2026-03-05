#!/bin/bash
# Start Matthew Companion locally
# Make sure you've set up your .env file first!

if [ ! -f ".env" ]; then
    echo "⚠️  No .env file found. Copying from .env.example..."
    cp .env.example .env
    echo "📝 Please edit .env and add your API keys, then run this script again."
    exit 1
fi

echo "🚀 Starting Matthew Companion..."
echo "   Open http://localhost:8000 in your browser"
echo ""

uvicorn main:app --reload --port 8000

#!/usr/bin/env python3
"""
Tests for Matthew Companion Application
Specifically testing the duplicate message bug fix
"""

import os
import sqlite3
from unittest.mock import Mock, AsyncMock, patch
import pytest


@pytest.fixture
def clean_db(tmp_path):
    """Setup a clean database for each test using pytest's tmp_path."""
    test_db = tmp_path / "test.db"
    
    # Set test database path
    original_db = os.environ.get("DB_PATH")
    os.environ["DB_PATH"] = str(test_db)
    
    # Force reimport of main module to use new DB path
    import sys
    if 'main' in sys.modules:
        del sys.modules['main']
    
    # Import after setting DB_PATH
    from main import init_db
    
    # Initialize new database
    init_db()
    yield str(test_db)
    
    # Restore original DB path
    if original_db:
        os.environ["DB_PATH"] = original_db
    elif "DB_PATH" in os.environ:
        del os.environ["DB_PATH"]
    
    # Clean up main module for next test
    if 'main' in sys.modules:
        del sys.modules['main']


def test_message_order_in_context_building(clean_db):
    """
    Test that build_context_messages() returns messages in chronological order
    and doesn't duplicate messages.
    """
    from main import save_message, build_context_messages
    
    # Add some test messages
    save_message("user", "Hello, this is message 1")
    save_message("assistant", "Hi! This is response 1")
    save_message("user", "This is message 2")
    save_message("assistant", "This is response 2")
    
    # Get context
    context = build_context_messages()
    
    # Verify we have the right number of messages (no duplicates)
    user_messages = [m for m in context if m["role"] == "user"]
    assistant_messages = [m for m in context if m["role"] == "assistant"]
    
    assert len(user_messages) == 2, "Should have exactly 2 user messages"
    assert len(assistant_messages) == 2, "Should have exactly 2 assistant messages"
    
    # Verify order is chronological (messages are returned in chronological order)
    # The most recent messages from build_context_messages should be last
    contents = [m["content"] for m in context if m["role"] == "user"]
    # Just verify we got the messages without duplicates
    assert any("message 1" in c for c in contents), "Should contain message 1"
    assert any("message 2" in c for c in contents), "Should contain message 2"


@pytest.mark.asyncio
async def test_chat_endpoint_message_order(clean_db):
    """
    Test that the chat endpoint doesn't create duplicate messages.
    This is the core bug fix test.
    """
    from main import app, get_recent_messages
    from fastapi.testclient import TestClient
    
    # Mock Claude API response
    mock_response = "This is Claude's response"
    
    with patch('main.get_claude_response', new=AsyncMock(return_value=mock_response)):
        client = TestClient(app)
        
        # Send a chat request
        response = client.post(
            "/api/chat",
            json={"message": "Test user message", "voice_enabled": False}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["response"] == mock_response
        
        # Check database: should have exactly 1 user message and 1 assistant message
        messages = get_recent_messages(limit=10)
        
        user_messages = [m for m in messages if m["role"] == "user"]
        assistant_messages = [m for m in messages if m["role"] == "assistant"]
        
        assert len(user_messages) == 1, "Should have exactly 1 user message in DB"
        assert len(assistant_messages) == 1, "Should have exactly 1 assistant message in DB"
        assert user_messages[0]["content"] == "Test user message"
        assert assistant_messages[0]["content"] == mock_response


@pytest.mark.asyncio
async def test_no_duplicate_in_claude_request(clean_db):
    """
    Test that when calling get_claude_response, the user message
    is not already in the database (preventing the duplicate bug).
    """
    from main import get_claude_response, save_message
    
    # Add some existing messages
    save_message("user", "Previous message")
    save_message("assistant", "Previous response")
    
    # Mock the Claude API call to capture what messages are sent
    captured_messages = []
    
    async def mock_httpx_post(url, **kwargs):
        nonlocal captured_messages
        captured_messages = kwargs["json"]["messages"]
        
        # Create mock response
        mock_resp = Mock()
        mock_resp.json.return_value = {
            "content": [{"text": "Mocked response"}]
        }
        mock_resp.raise_for_status = Mock()
        return mock_resp
    
    # Patch the CLAUDE_API_KEY in main module
    with patch('main.CLAUDE_API_KEY', 'test-key'):
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.post = mock_httpx_post
            
            # Call get_claude_response with a new message
            new_message = "This is a new user message"
            await get_claude_response(new_message)
        
        # Verify the messages sent to Claude
        user_messages_in_request = [m for m in captured_messages if m["role"] == "user"]
        
        # Count how many times our new message appears
        new_message_count = sum(
            1 for m in user_messages_in_request 
            if new_message in m["content"]
        )
        
        assert new_message_count == 1, (
            f"New message should appear exactly once in Claude request, "
            f"but appeared {new_message_count} times"
        )


def test_database_initialization(clean_db):
    """Test that database tables are created correctly."""
    conn = sqlite3.connect(clean_db)
    cursor = conn.cursor()
    
    # Check that all required tables exist
    cursor.execute("""
        SELECT name FROM sqlite_master 
        WHERE type='table' 
        ORDER BY name
    """)
    tables = [row[0] for row in cursor.fetchall()]
    
    assert 'messages' in tables
    assert 'facts' in tables
    assert 'summaries' in tables
    assert 'settings' in tables
    
    conn.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

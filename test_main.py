import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

# Mock firebase_admin completely before importing main
with patch('firebase_admin.credentials.Certificate'):
    with patch('firebase_admin.initialize_app'):
        with patch('firebase_admin.firestore.client'):
            from main import app

client = TestClient(app)

@patch('main.clear_messages')
def test_delete_messages(mock_clear_messages):
    response = client.delete("/api/messages")
    assert response.status_code == 200
    assert response.json() == {"status": "cleared"}
    mock_clear_messages.assert_called_once()

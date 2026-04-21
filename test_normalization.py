import sys
from unittest.mock import MagicMock

# Mock dependencies that might be missing in some environments
mock_modules = [
    'firebase_admin',
    'firebase_admin.credentials',
    'firebase_admin.firestore',
    'fastapi',
    'fastapi.staticfiles',
    'fastapi.responses',
    'pydantic'
]
for module in mock_modules:
    sys.modules[module] = MagicMock()

import pytest
from main import _merge_consecutive_roles

def test_merge_consecutive_roles_empty():
    assert _merge_consecutive_roles([]) == []

def test_merge_consecutive_roles_single():
    messages = [{"role": "user", "content": "hello"}]
    assert _merge_consecutive_roles(messages) == messages

def test_merge_consecutive_roles_alternating():
    messages = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
        {"role": "user", "content": "how are you?"}
    ]
    assert _merge_consecutive_roles(messages) == messages

def test_merge_consecutive_roles_consecutive_user():
    messages = [
        {"role": "user", "content": "hello"},
        {"role": "user", "content": "world"}
    ]
    expected = [
        {"role": "user", "content": "hello\nworld"}
    ]
    assert _merge_consecutive_roles(messages) == expected

def test_merge_consecutive_roles_consecutive_assistant():
    messages = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
        {"role": "assistant", "content": "there"}
    ]
    expected = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi\nthere"}
    ]
    assert _merge_consecutive_roles(messages) == expected

def test_merge_consecutive_roles_multiple_groups():
    messages = [
        {"role": "user", "content": "u1"},
        {"role": "user", "content": "u2"},
        {"role": "assistant", "content": "a1"},
        {"role": "assistant", "content": "a2"},
        {"role": "assistant", "content": "a3"},
        {"role": "user", "content": "u3"}
    ]
    expected = [
        {"role": "user", "content": "u1\nu2"},
        {"role": "assistant", "content": "a1\na2\na3"},
        {"role": "user", "content": "u3"}
    ]
    assert _merge_consecutive_roles(messages) == expected

def test_merge_consecutive_roles_preserves_extra_keys():
    messages = [
        {"role": "user", "content": "u1", "id": "1"},
        {"role": "user", "content": "u2", "id": "2"}
    ]
    result = _merge_consecutive_roles(messages)
    # It should preserve the keys of the first message in a group
    assert result == [{"role": "user", "content": "u1\nu2", "id": "1"}]
    # Ensure it's a copy
    assert result[0] is not messages[0]

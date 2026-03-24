import pytest
from prompts import build_memory_block

def test_build_memory_block_empty():
    """Test with empty summaries and facts lists."""
    result = build_memory_block([], [])
    assert result == ""

def test_build_memory_block_only_summaries():
    """Test with only summaries provided."""
    summaries = [
        {
            "tag": "vacation",
            "period_start": "2023-01-01T00:00:00Z",
            "period_end": "2023-01-07T00:00:00Z",
            "summary": "Went to Hawaii."
        }
    ]
    result = build_memory_block(summaries, [])

    assert "<long_term_memory>" in result
    assert "Compressed summaries from previous conversations:" in result
    assert "[2023-01-01 to 2023-01-07] [vacation]: Went to Hawaii." in result
    assert "</long_term_memory>" in result
    assert "<known_facts_about_tasha>" not in result

def test_build_memory_block_only_facts():
    """Test with only facts provided."""
    facts = [
        {
            "category": "preferences",
            "fact": "Likes coffee."
        }
    ]
    result = build_memory_block([], facts)

    assert "<known_facts_about_tasha>" in result
    assert "[preferences] Likes coffee." in result
    assert "</known_facts_about_tasha>" in result
    assert "<long_term_memory>" not in result

def test_build_memory_block_both():
    """Test with both summaries and facts provided."""
    summaries = [
        {
            "tag": "work",
            "period_start": "2023-02-01T00:00:00Z",
            "period_end": "2023-02-28T00:00:00Z",
            "summary": "Finished the big project."
        }
    ]
    facts = [
        {
            "category": "hobby",
            "fact": "Plays guitar."
        }
    ]
    result = build_memory_block(summaries, facts)

    assert "<long_term_memory>" in result
    assert "[2023-02-01 to 2023-02-28] [work]: Finished the big project." in result
    assert "<known_facts_about_tasha>" in result
    assert "[hobby] Plays guitar." in result

def test_build_memory_block_missing_keys():
    """Test resilience when dictionary keys are missing."""
    summaries = [
        {
            # Missing tag, period_start, period_end
            "summary": "Just a summary."
        }
    ]
    facts = [
        {
            # Missing category
            "fact": "A random fact."
        }
    ]
    result = build_memory_block(summaries, facts)

    # Check default fallbacks
    assert "[? to ?]: Just a summary." in result
    assert "[general] A random fact." in result

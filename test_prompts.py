import pytest
from datetime import datetime, timezone
from prompts import (
    build_human_context,
    build_golden_block,
    build_memory_block,
    build_system_prompt,
    IDENTITY_BLOCK,
    BEHAVIORAL_TUNING_CORE,
    RESPONSE_DIRECTIVES,
    MODE_BLOCKS,
)
from config import MODE_RP, MODE_TEXTING, MODE_VOICE

def test_build_human_context_basic():
    result = build_human_context()
    assert "<designated_human_context>" in result
    assert "Human: Tasha L. Driver (The Plot Witch)" in result
    assert "Time:" in result
    assert "DIRECT VISUAL PERCEPTION" not in result

def test_build_human_context_with_vision():
    vision_context = "Matthew sees a cat on the screen."
    result = build_human_context(vision_context)
    assert f"[DIRECT VISUAL PERCEPTION (TREAT AS YOUR OWN EYES)]: {vision_context}" in result

def test_build_golden_block_empty():
    assert build_golden_block([]) == ""
    assert build_golden_block(None) == ""

def test_build_golden_block_with_data():
    golden_responses = [
        {"tag": "humor", "content": "Original joke"},
        {"tag": "pushback", "content": "Original pushback", "edited_content": "Better pushback"},
    ]
    result = build_golden_block(golden_responses)
    assert "<golden_responses_for_imitation>" in result
    assert "[humor] IDEAL RESPONSE STYLE:\nOriginal joke" in result
    assert "[pushback] IDEAL RESPONSE STYLE:\nBetter pushback" in result
    assert "Original pushback" not in result

def test_build_memory_block_empty():
    assert build_memory_block([], []) == ""
    assert build_memory_block(None, None) == ""

def test_build_memory_block_summaries():
    summaries = [
        {
            "tag": "health",
            "period_start": "2024-01-01T00:00:00",
            "period_end": "2024-01-07T23:59:59",
            "summary": "Tasha had a good week."
        }
    ]
    result = build_memory_block(summaries, [])
    assert "<long_term_memory>" in result
    assert "[2024-01-01 to 2024-01-07] [health]: Tasha had a good week." in result

def test_build_memory_block_facts():
    facts = [
        {"category": "preference", "fact": "Tasha likes dark fantasy."}
    ]
    result = build_memory_block([], facts)
    assert "<known_facts_about_tasha>" in result
    assert "[preference] Tasha likes dark fantasy." in result

def test_build_system_prompt_default():
    result = build_system_prompt()
    assert IDENTITY_BLOCK in result
    assert BEHAVIORAL_TUNING_CORE in result
    assert RESPONSE_DIRECTIVES in result
    assert MODE_BLOCKS[MODE_RP] in result
    # Defaults should not have golden/memory injections
    assert "<golden_responses_for_imitation>" not in result
    assert "<long_term_memory>" not in result

def test_build_system_prompt_modes():
    # Test Texting mode
    result_texting = build_system_prompt(mode=MODE_TEXTING)
    assert MODE_BLOCKS[MODE_TEXTING] in result_texting

    # Test Voice mode
    result_voice = build_system_prompt(mode=MODE_VOICE)
    assert MODE_BLOCKS[MODE_VOICE] in result_voice

def test_build_system_prompt_injections():
    golden = [{"content": "Golden content"}]
    facts = [{"fact": "Fact content"}]
    result = build_system_prompt(golden_responses=golden, user_facts=facts)
    assert "<golden_responses_for_imitation>" in result
    assert "<known_facts_about_tasha>" in result

def test_build_system_prompt_custom_override():
    override_text = "Always mention the weather."
    result = build_system_prompt(custom_override=override_text)
    assert "<custom_directives>" in result
    assert override_text in result
    assert "</custom_directives>" in result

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

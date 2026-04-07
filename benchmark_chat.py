import asyncio
import time
from unittest.mock import patch

from main import chat, ChatRequest
import main

async def run_benchmark():
    req = ChatRequest(message="hello", image_base64="data:image/jpeg;base64,mock", mode="rp")

    async def mock_analyze_screen(*args):
        await asyncio.sleep(1.0)  # Simulate Vision API latency (1s)
        return "mock vision report"

    def mock_save_message(*args, **kwargs):
        time.sleep(0.1)  # Simulate DB save (100ms)
        return "msg_id"

    def mock_fetch_golden(*args):
        time.sleep(0.2) # Simulate DB read (200ms)
        return []

    def mock_fetch_summaries(*args):
        time.sleep(0.2) # Simulate DB read (200ms)
        return []

    def mock_fetch_facts(*args):
        time.sleep(0.2) # Simulate DB read (200ms)
        return []

    def mock_fetch_setting(*args):
        time.sleep(0.2) # Simulate DB read (200ms)
        return ""

    def mock_get_recent_messages(*args):
        time.sleep(0.2) # Simulate DB read (200ms)
        return [{"role": "user", "content": "hello"}]

    async def mock_call_llm(*args):
        await asyncio.sleep(0.5) # Simulate LLM latency (500ms)
        return "mock response"

    async def mock_maybe_summarize(*args):
        pass

    with patch('main.analyze_screen', new=mock_analyze_screen), \
         patch('main.save_message', side_effect=mock_save_message), \
         patch('main.get_golden_responses', side_effect=mock_fetch_golden), \
         patch('main.get_memory_summaries', side_effect=mock_fetch_summaries), \
         patch('main.get_user_facts', side_effect=mock_fetch_facts), \
         patch('main.get_setting', side_effect=mock_fetch_setting), \
         patch('main.get_recent_messages', side_effect=mock_get_recent_messages), \
         patch('main.call_llm', new=mock_call_llm), \
         patch('main.maybe_summarize_old_messages', new=mock_maybe_summarize):

         start = time.time()
         await chat(req)
         end = time.time()
         return end - start

if __name__ == "__main__":
    t = asyncio.run(run_benchmark())
    print(f"Time taken: {t:.4f} seconds")
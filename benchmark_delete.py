import asyncio
import time
import httpx
import uvicorn
from contextlib import asynccontextmanager
import threading
from unittest.mock import patch, MagicMock

# Create mock objects
mock_client = MagicMock()
mock_db = MagicMock()
mock_app = MagicMock()

# Patch the get_db function to avoid any Firebase initialization
import sys

def mock_get_db():
    return mock_db

# Patch before importing anything else
patcher = patch('memory.get_db', side_effect=mock_get_db)
patcher.start()

# Now import the app
from main import app
import memory

# Mock the clear_messages function directly to simulate slowness
original_clear_messages = memory.clear_messages

def slow_clear_messages():
    print("Mock clearing messages...")
    time.sleep(2) # Simulate 2 seconds of synchronous blocking I/O
    print("Done clearing.")

import main
main.clear_messages = slow_clear_messages

async def run_benchmark():
    print("Starting server in background...")
    # Start the server in a separate thread
    config = uvicorn.Config(app, host="127.0.0.1", port=8003, log_level="error")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run)
    thread.start()

    # Wait for server to start
    await asyncio.sleep(2)

    try:
        async with httpx.AsyncClient() as client:
            print("Sending DELETE request...")

            # Start background task to hit another endpoint to check if it's blocked
            async def hit_health_check():
                await asyncio.sleep(0.5) # Wait half a second after starting the delete
                print("Sending health check...")
                t0 = time.time()
                try:
                    res = await client.get("http://127.0.0.1:8003/api/messages")
                    t1 = time.time()
                    print(f"Health check took {t1-t0:.4f} seconds (status: {res.status_code})")
                    return t1-t0
                except Exception as e:
                    print(f"Health check failed: {e}")
                    return None


            # Run both concurrently
            health_task = asyncio.create_task(hit_health_check())

            start_time = time.time()
            response = await client.delete("http://127.0.0.1:8003/api/messages")
            end_time = time.time()

            health_time = await health_task

            print(f"Delete Status: {response.status_code}")
            print(f"Delete Time taken: {end_time - start_time:.4f} seconds")

            if health_time is not None and health_time > 1.0:
                print("SERVER WAS BLOCKED! The synchronous call blocked the event loop.")
            else:
                print("SERVER WAS NOT BLOCKED! The event loop remained responsive.")

    finally:
        server.should_exit = True
        thread.join()

if __name__ == "__main__":
    asyncio.run(run_benchmark())

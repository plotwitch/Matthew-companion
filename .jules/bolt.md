## 2024-05-18 - Optimized Firestore Document Counting
**Learning:** In `google-cloud-firestore`, counting documents in a collection using `.stream()` followed by `sum(1 for _ in stream)` is a performance bottleneck. It loads the entire document contents into memory client-side, consuming bandwidth and increasing response time linearly with collection size O(N).
**Action:** Always use the built-in server-side aggregation query `.count().get()` for fetching counts. This executes entirely on the backend and returns only the integer count. Since `google-cloud-firestore` returns a nested list of `AggregationResult`, the count is accessed via `query.count().get()[0][0].value`.

## 2026-03-26 - Prevent event loop blocking in FastAPI endpoints with sync I/O
**Learning:** In FastAPI, endpoints defined with `async def` execute directly on the main thread's event loop. If they contain synchronous blocking I/O (like calling blocking `google-cloud-firestore` operations), they will block the entire server from handling concurrent requests.
**Action:** When an endpoint performs purely synchronous operations (e.g., synchronous DB calls), define it as a standard `def` instead of `async def`. FastAPI will then automatically execute it in a separate threadpool (`anyio.to_thread.run_sync`), keeping the main event loop non-blocking and responsive to concurrent requests.

## 2024-05-24 - Async Firestore Fetch Optimization
**Learning:** Multiple synchronous database calls to Firestore in FastAPI's async context can significantly block the event loop and degrade performance. While individual synchronous calls can be offloaded, sequential offloading still incurs additive latency.
**Action:** When performing independent DB reads (e.g., fetching configs, summaries, and golden examples for prompt building), group them into functions and execute them concurrently using `await asyncio.gather(asyncio.to_thread(func1), ...)` to minimize overall latency and free up the main event loop.
## 2026-04-05 - Parallelize Vision API with Database Queries
**Learning:** In a multimodal endpoint, running slow LLM vision APIs sequentially with database context queries adds unnecessary latency. Hiding synchronous DB latency inside the 2-5s window of the vision API call by using `asyncio.gather()` is a powerful optimization pattern.
**Action:** Always look for opportunities to run slow external I/O (like LLM APIs) concurrently with internal database reads.

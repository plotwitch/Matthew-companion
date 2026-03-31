## 2024-05-18 - Optimized Firestore Document Counting
**Learning:** In `google-cloud-firestore`, counting documents in a collection using `.stream()` followed by `sum(1 for _ in stream)` is a performance bottleneck. It loads the entire document contents into memory client-side, consuming bandwidth and increasing response time linearly with collection size O(N).
**Action:** Always use the built-in server-side aggregation query `.count().get()` for fetching counts. This executes entirely on the backend and returns only the integer count. Since `google-cloud-firestore` returns a nested list of `AggregationResult`, the count is accessed via `query.count().get()[0][0].value`.

## 2026-03-26 - Prevent event loop blocking in FastAPI endpoints with sync I/O
**Learning:** In FastAPI, endpoints defined with `async def` execute directly on the main thread's event loop. If they contain synchronous blocking I/O (like calling blocking `google-cloud-firestore` operations), they will block the entire server from handling concurrent requests.
**Action:** When an endpoint performs purely synchronous operations (e.g., synchronous DB calls), define it as a standard `def` instead of `async def`. FastAPI will then automatically execute it in a separate threadpool (`anyio.to_thread.run_sync`), keeping the main event loop non-blocking and responsive to concurrent requests.

## 2026-03-26 - Parallelize Independent Blocking DB Queries in async def
**Learning:** Executing multiple independent blocking DB queries sequentially within an `async def` function (even if offloaded via `asyncio.to_thread`) scales response time linearly O(N), artificially increasing latency for users when data can be fetched independently.
**Action:** If multiple independent DB queries must be resolved before proceeding (e.g., fetching user facts, golden responses, summaries, and overrides separately), wrap each in `asyncio.to_thread()` and await them concurrently using `asyncio.gather(..., return_exceptions=True)`. This caps total DB query latency to the maximum duration among the group `max(T1, T2...)` rather than their sum.

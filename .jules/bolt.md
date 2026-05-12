## 2024-05-18 - Optimized Firestore Document Counting
**Learning:** In `google-cloud-firestore`, counting documents in a collection using `.stream()` followed by `sum(1 for _ in stream)` is a performance bottleneck. It loads the entire document contents into memory client-side, consuming bandwidth and increasing response time linearly with collection size O(N).
**Action:** Always use the built-in server-side aggregation query `.count().get()` for fetching counts. This executes entirely on the backend and returns only the integer count. Since `google-cloud-firestore` returns a nested list of `AggregationResult`, the count is accessed via `query.count().get()[0][0].value`.

## 2026-03-26 - Prevent event loop blocking in FastAPI endpoints with sync I/O
**Learning:** In FastAPI, endpoints defined with `async def` execute directly on the main thread's event loop. If they contain synchronous blocking I/O (like calling blocking `google-cloud-firestore` operations), they will block the entire server from handling concurrent requests.
**Action:** When an endpoint performs purely synchronous operations (e.g., synchronous DB calls), define it as a standard `def` instead of `async def`. FastAPI will then automatically execute it in a separate threadpool (`anyio.to_thread.run_sync`), keeping the main event loop non-blocking and responsive to concurrent requests.

## 2024-05-24 - Async Firestore Fetch Optimization
**Learning:** Multiple synchronous database calls to Firestore in FastAPI's async context can significantly block the event loop and degrade performance. While individual synchronous calls can be offloaded, sequential offloading still incurs additive latency.
**Action:** When performing independent DB reads (e.g., fetching configs, summaries, and golden examples for prompt building), group them into functions and execute them concurrently using `await asyncio.gather(asyncio.to_thread(func1), ...)` to minimize overall latency and free up the main event loop.

## 2024-05-30 - Firestore Bulk Deletion Optimization
**Learning:** Using `collection.stream()` in `google-cloud-firestore` for bulk deletions unnecessarily loads full document contents (`DocumentSnapshot`) into memory client-side. This consumes significant memory and network bandwidth when iterating over large collections just to call `batch.delete(doc.reference)`.
**Action:** Always use `collection.list_documents()` when bulk deleting or when only document IDs are needed. It efficiently returns lightweight `DocumentReference` objects, significantly reducing network payload and memory overhead. Update deletion logic to use `batch.delete(doc)` directly.

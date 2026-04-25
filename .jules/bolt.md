## 2024-05-18 - Optimized Firestore Document Counting
**Learning:** In `google-cloud-firestore`, counting documents in a collection using `.stream()` followed by `sum(1 for _ in stream)` is a performance bottleneck. It loads the entire document contents into memory client-side, consuming bandwidth and increasing response time linearly with collection size O(N).
**Action:** Always use the built-in server-side aggregation query `.count().get()` for fetching counts. This executes entirely on the backend and returns only the integer count. Since `google-cloud-firestore` returns a nested list of `AggregationResult`, the count is accessed via `query.count().get()[0][0].value`.

## 2026-03-26 - Prevent event loop blocking in FastAPI endpoints with sync I/O
**Learning:** In FastAPI, endpoints defined with `async def` execute directly on the main thread's event loop. If they contain synchronous blocking I/O (like calling blocking `google-cloud-firestore` operations), they will block the entire server from handling concurrent requests.
**Action:** When an endpoint performs purely synchronous operations (e.g., synchronous DB calls), define it as a standard `def` instead of `async def`. FastAPI will then automatically execute it in a separate threadpool (`anyio.to_thread.run_sync`), keeping the main event loop non-blocking and responsive to concurrent requests.

## 2024-05-24 - Async Firestore Fetch Optimization
**Learning:** Multiple synchronous database calls to Firestore in FastAPI's async context can significantly block the event loop and degrade performance. While individual synchronous calls can be offloaded, sequential offloading still incurs additive latency.
**Action:** When performing independent DB reads (e.g., fetching configs, summaries, and golden examples for prompt building), group them into functions and execute them concurrently using `await asyncio.gather(asyncio.to_thread(func1), ...)` to minimize overall latency and free up the main event loop.

## 2024-05-25 - Firestore list_documents vs stream for bulk deletion
**Learning:** Using `.stream()` to retrieve documents for a bulk deletion is highly inefficient. `.stream()` downloads the full document content (as `DocumentSnapshot`s) into memory. For large collections, this results in significant network bandwidth waste and OOM risks on the client.
**Action:** When performing bulk deletions or when only the document IDs are needed, use `.list_documents()` instead. This method yields lightweight `DocumentReference` objects without fetching the underlying document data, dramatically speeding up the operation and reducing memory overhead. Ensure you call `batch.delete(doc)` rather than `batch.delete(doc.reference)` since `list_documents` yields references directly.

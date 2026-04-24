import os
import time
from google.cloud import firestore

# Set environment variable to force Firestore to use the emulator
os.environ["FIRESTORE_EMULATOR_HOST"] = "127.0.0.1:8080"
# Ensure ADC isn't somehow used
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = ""

def init_db():
    # Use google.cloud.firestore directly instead of firebase_admin for easier emulator setup
    return firestore.Client(project="demo-no-project")

def seed_data(db, count):
    print(f"Seeding {count} documents...")
    batch = db.batch()
    docs_seeded = 0
    for i in range(count):
        doc_ref = db.collection("messages").document(f"msg_{i}")
        batch.set(doc_ref, {"summarized": False, "content": f"Test message {i}"})
        docs_seeded += 1

        # Firestore batch limit is 500
        if docs_seeded % 500 == 0:
            batch.commit()
            batch = db.batch()

    if docs_seeded % 500 != 0:
        batch.commit()
    print(f"Successfully seeded {count} documents.")

def count_with_stream(db):
    query = db.collection("messages").where("summarized", "==", False)
    return sum(1 for _ in query.stream())

def count_with_aggregation(db):
    from google.cloud import firestore
    query = db.collection("messages").where(filter=firestore.FieldFilter("summarized", "==", False))
    return query.count().get()[0][0].value

if __name__ == "__main__":
    db = init_db()

    # Clean up existing docs
    # ⚡ Bolt: Use .list_documents() instead of .stream() to avoid loading full
    # document contents into memory during bulk deletions, saving bandwidth and memory.
    docs = db.collection("messages").list_documents()
    batch = db.batch()
    d_count = 0
    for doc_ref in docs:
        batch.delete(doc_ref)
        d_count += 1
        if d_count % 500 == 0:
            batch.commit()
            batch = db.batch()
    if d_count % 500 != 0:
        batch.commit()

    # Seed 5000 docs to show a noticeable difference
    NUM_DOCS = 5000
    seed_data(db, NUM_DOCS)

    print("\n--- Running Benchmark ---")

    # Benchmark stream()
    stream_times = []
    for _ in range(5):
        start_time = time.time()
        c = count_with_stream(db)
        duration = time.time() - start_time
        stream_times.append(duration)
        assert c == NUM_DOCS

    avg_stream = sum(stream_times) / len(stream_times)
    print(f"Average time using stream(): {avg_stream:.4f} seconds")

    # Benchmark count()
    count_times = []
    for _ in range(5):
        start_time = time.time()
        c = count_with_aggregation(db)
        duration = time.time() - start_time
        count_times.append(duration)
        assert c == NUM_DOCS

    avg_count = sum(count_times) / len(count_times)
    print(f"Average time using count(): {avg_count:.4f} seconds")

    print("\nBenchmark complete.")

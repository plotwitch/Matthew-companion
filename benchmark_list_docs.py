import os
import time
from google.cloud import firestore

# Set environment variable to force Firestore to use the emulator
os.environ["FIRESTORE_EMULATOR_HOST"] = "127.0.0.1:8080"
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = ""

def init_db():
    return firestore.Client(project="demo-no-project")

def seed_data(db, count):
    print(f"Seeding {count} documents...")
    batch = db.batch()
    docs_seeded = 0
    for i in range(count):
        doc_ref = db.collection("messages").document(f"msg_{i}")
        batch.set(doc_ref, {"summarized": False, "content": "Test message " * 100})
        docs_seeded += 1

        if docs_seeded % 500 == 0:
            batch.commit()
            batch = db.batch()

    if docs_seeded % 500 != 0:
        batch.commit()
    print(f"Successfully seeded {count} documents.")

def fetch_with_stream(db):
    return list(db.collection("messages").stream())

def fetch_with_list_documents(db):
    return list(db.collection("messages").list_documents())

def clean_with_list_documents(db):
    docs = db.collection("messages").list_documents()
    batch = db.batch()
    d_count = 0
    for doc in docs:
        batch.delete(doc)
        d_count += 1
        if d_count % 500 == 0:
            batch.commit()
            batch = db.batch()
    if d_count % 500 != 0:
        batch.commit()

if __name__ == "__main__":
    db = init_db()

    clean_with_list_documents(db)

    NUM_DOCS = 5000
    seed_data(db, NUM_DOCS)

    print("\n--- Running Benchmark ---")

    start_time = time.time()
    docs_stream = fetch_with_stream(db)
    stream_duration = time.time() - start_time
    print(f"Time using stream(): {stream_duration:.4f} seconds")

    start_time = time.time()
    docs_list = fetch_with_list_documents(db)
    list_duration = time.time() - start_time
    print(f"Time using list_documents(): {list_duration:.4f} seconds")

    clean_with_list_documents(db)

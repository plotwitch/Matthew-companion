"""
Matthew Companion — Memory & Persistence Layer
Firebase Firestore backend with tag/filter system, golden responses,
memory summarization, and user facts.

Firestore Collections:
  - messages: Chat history with like/edit tracking
  - memory_summaries: Compressed conversation summaries (tagged)
  - user_facts: Categorical facts about Tasha
  - settings: System prompt overrides and voice config
"""

import uuid
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx
import firebase_admin
from firebase_admin import credentials, firestore

import json

from config import (
    FIREBASE_SERVICE_ACCOUNT_PATH,
    FIREBASE_SERVICE_ACCOUNT_JSON,
    OPENROUTER_API_KEY,
    LLM_MODEL,
    MAX_RECENT_MESSAGES,
    SUMMARY_THRESHOLD,
    GOLDEN_RESPONSE_LIMIT,
    GOLDEN_TAGS,
)

logger = logging.getLogger("matthew.memory")

# ---------------------------------------------------------------------------
# Firebase Initialization
# ---------------------------------------------------------------------------

def init_firebase():
    """Initialize Firebase Admin SDK with proper error handling."""
    if firebase_admin._apps:
        return firestore.client()

    try:
        # Priority 1: JSON string from environment variable (Railway / cloud deploys)
        if FIREBASE_SERVICE_ACCOUNT_JSON:
            sa_dict = json.loads(FIREBASE_SERVICE_ACCOUNT_JSON)
            cred = credentials.Certificate(sa_dict)
            firebase_admin.initialize_app(credential=cred)
            logger.info("Firebase initialized from FIREBASE_SERVICE_ACCOUNT_JSON env var")
            return firestore.client()

        # Priority 2: Service account file path (local dev)
        if FIREBASE_SERVICE_ACCOUNT_PATH:
            cred = credentials.Certificate(FIREBASE_SERVICE_ACCOUNT_PATH)
            firebase_admin.initialize_app(credential=cred)
            logger.info(f"Firebase initialized with service account file: {FIREBASE_SERVICE_ACCOUNT_PATH}")
            return firestore.client()

        # Priority 3: Application Default Credentials (GCP Cloud Run)
        firebase_admin.initialize_app()
        logger.info("Firebase initialized with Application Default Credentials")
    except Exception as init_error:
        logger.error(f"Firebase initialization failed: {init_error}")
        raise RuntimeError(
            "Cannot initialize Firebase. Set FIREBASE_SERVICE_ACCOUNT_JSON (for cloud) "
            "or FIREBASE_SERVICE_ACCOUNT_PATH (for local dev), or configure ADC."
        ) from init_error

    return firestore.client()


# Module-level db reference — initialized in app startup
db: Optional[firestore.Client] = None


def get_db() -> firestore.Client:
    """Get the Firestore client, initializing if needed."""
    global db
    if db is None:
        db = init_firebase()
    return db


# ---------------------------------------------------------------------------
# Message Operations
# ---------------------------------------------------------------------------

def save_message(role: str, content: str, meta: Optional[dict] = None) -> str:
    """Save a message to Firestore. Returns the message ID."""
    msg_id = str(uuid.uuid4())
    doc = {
        "id": msg_id,
        "role": role,
        "content": content,
        "timestamp": datetime.now(timezone.utc),
        "is_liked": False,
        "edited_content": None,
        "summarized": False,
        "tag": None,
    }
    if meta:
        doc.update(meta)

    get_db().collection("messages").document(msg_id).set(doc)
    return msg_id


def _get_recent_message_docs(limit: int):
    """Helper function to fetch recent message documents."""
    return (
        get_db()
        .collection("messages")
        .order_by("timestamp", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .get()
    )


def get_recent_messages(limit: int = MAX_RECENT_MESSAGES) -> list[dict]:
    """Get recent messages for conversation context, in chronological order."""
    docs = _get_recent_message_docs(limit)
    messages = []
    for d in reversed(list(docs)):
        item = d.to_dict()
        content = item.get("edited_content") or item.get("content")
        messages.append({"role": item["role"], "content": content})
    return messages


def get_message_history(limit: int = 50) -> list[dict]:
    """Get messages with full metadata for API/UI display."""
    docs = _get_recent_message_docs(limit)
    return [d.to_dict() for d in reversed(list(docs))]


def rate_message(msg_id: str, liked: bool, tag: Optional[str] = None):
    """Like/unlike a message. Optionally tag it for golden response categorization."""
    update = {"is_liked": liked}
    if tag and tag in GOLDEN_TAGS:
        update["tag"] = tag
    get_db().collection("messages").document(msg_id).update(update)


def edit_message(msg_id: str, content: str, tag: Optional[str] = None):
    """Edit a message (auto-likes it). Optionally tag for golden responses."""
    update = {"edited_content": content, "is_liked": True}
    if tag and tag in GOLDEN_TAGS:
        update["tag"] = tag
    get_db().collection("messages").document(msg_id).update(update)


# ---------------------------------------------------------------------------
# Golden Response System (Few-Shot Behavioral Weighting)
# ---------------------------------------------------------------------------

def get_golden_responses(
    limit: int = GOLDEN_RESPONSE_LIMIT,
    tag_filter: Optional[str] = None,
) -> list[dict]:
    """
    Retrieve liked/edited assistant messages for style imitation.
    Optionally filter by category tag.

    NOTE: Composite index required in Firestore for:
      Collection: messages
      Fields: is_liked ASC, role ASC, timestamp DESC
    If filtering by tag, additional index needed:
      Fields: is_liked ASC, role ASC, tag ASC, timestamp DESC
    """
    query = (
        get_db()
        .collection("messages")
        .where("is_liked", "==", True)
        .where("role", "==", "assistant")
    )

    if tag_filter and tag_filter in GOLDEN_TAGS:
        query = query.where("tag", "==", tag_filter)

    docs = (
        query
        .order_by("timestamp", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .get()
    )

    results = []
    for d in docs:
        item = d.to_dict()
        results.append({
            "content": item.get("content", ""),
            "edited_content": item.get("edited_content"),
            "tag": item.get("tag", "general"),
            "timestamp": item.get("timestamp"),
        })
    return results


# ---------------------------------------------------------------------------
# Memory Summarization
# ---------------------------------------------------------------------------

def get_unsummarized_count() -> int:
    """Count messages that haven't been summarized yet."""
    query = (
        get_db()
        .collection("messages")
        .where(filter=firestore.FieldFilter("summarized", "==", False))
    )
    # Use server-side COUNT aggregation query (much faster than .stream())
    results = query.count().get()
    return results[0][0].value


def get_memory_summaries(limit: int = 5) -> list[dict]:
    """Get recent memory summaries for long-term context injection."""
    docs = (
        get_db()
        .collection("memory_summaries")
        .order_by("period_end", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .get()
    )
    return [d.to_dict() for d in reversed(list(docs))]


async def maybe_summarize_old_messages():
    """
    If unsummarized message count exceeds threshold, compress older ones
    into a summary using Claude. Preserves recent messages unsummarized.
    """
    count = get_unsummarized_count()
    logger.info(f"Unsummarized message count: {count}, threshold: {SUMMARY_THRESHOLD}")
    if count < SUMMARY_THRESHOLD:
        return

    # Get oldest unsummarized messages (keep recent ones raw)
    to_summarize_count = count - MAX_RECENT_MESSAGES
    min_to_summarize = max(1, SUMMARY_THRESHOLD - MAX_RECENT_MESSAGES)

    if to_summarize_count < min_to_summarize:
        logger.info(f"Only {to_summarize_count} messages to summarize (need {min_to_summarize}+), skipping")
        return

    logger.info(f"Summarizing {to_summarize_count} oldest unsummarized messages")

    docs = (
        get_db()
        .collection("messages")
        .where("summarized", "==", False)
        .order_by("timestamp")
        .limit(to_summarize_count)
        .get()
    )

    rows = [d.to_dict() for d in docs]
    if len(rows) < min_to_summarize:
        return

    # Build conversation excerpt
    conversation_text = "\n".join(
        f"{r['role']}: {r.get('edited_content') or r.get('content', '')}"
        for r in rows
    )

    period_start = str(rows[0].get("timestamp", ""))
    period_end = str(rows[-1].get("timestamp", ""))

    # Ask Claude to summarize
    summary = await _call_llm_for_summary(conversation_text)
    if not summary:
        return

    # Save summary
    summary_id = str(uuid.uuid4())
    get_db().collection("memory_summaries").document(summary_id).set({
        "id": summary_id,
        "summary": summary,
        "period_start": period_start,
        "period_end": period_end,
        "message_count": len(rows),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tag": None,  # Can be manually tagged later
    })

    # Mark messages as summarized (batch write for efficiency)
    batch = get_db().batch()
    for row in rows:
        ref = get_db().collection("messages").document(row["id"])
        batch.update(ref, {"summarized": True})
    batch.commit()

    logger.info(f"Summarized {len(rows)} messages into summary {summary_id}")


async def _call_llm_for_summary(conversation_text: str) -> Optional[str]:
    """Use OpenRouter (GLM-5) to summarize a conversation segment."""
    if not OPENROUTER_API_KEY:
        logger.warning("OpenRouter API key not set — cannot generate summary")
        return None

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": LLM_MODEL,
                    "max_tokens": 500,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a memory summarizer for Matthew, an AI companion. "
                                "Condense this conversation into key facts, emotional beats, "
                                "decisions made, and anything Tasha shared about herself. "
                                "Write in third person. Be concise but preserve important details. "
                                "Format: a short paragraph, not bullet points."
                            ),
                        },
                        {"role": "user", "content": conversation_text},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"Summary generation failed: {e}", exc_info=True)
            return None


# ---------------------------------------------------------------------------
# User Facts
# ---------------------------------------------------------------------------

def get_user_facts(limit: int = 20) -> list[dict]:
    """Get stored facts about Tasha, ordered by most recently referenced."""
    docs = (
        get_db()
        .collection("user_facts")
        .order_by("last_referenced", direction=firestore.Query.DESCENDING)
        .limit(limit)
        .get()
    )
    return [d.to_dict() for d in docs]


def save_user_fact(category: str, fact: str, source_message_id: Optional[str] = None):
    """Save a new fact about Tasha."""
    fact_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    get_db().collection("user_facts").document(fact_id).set({
        "id": fact_id,
        "category": category,
        "fact": fact,
        "source_message_id": source_message_id,
        "created_at": now,
        "last_referenced": now,
    })


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def get_setting(key: str, default: str = "") -> str:
    """Get a setting value from Firestore."""
    doc = get_db().collection("settings").document(key).get()
    if doc.exists:
        return doc.to_dict().get("value", default)
    return default


def save_setting(key: str, value: str):
    """Save a setting to Firestore."""
    get_db().collection("settings").document(key).set({"value": value})


# ---------------------------------------------------------------------------
# Clear / Admin Operations
# ---------------------------------------------------------------------------

def clear_messages():
    """Delete all messages (keeps summaries and facts). Use with caution."""
    batch = get_db().batch()

    # PERFORMANCE OPTIMIZATION:
    # Use list_documents() instead of stream() when bulk deleting.
    # stream() downloads the full document contents into memory client-side,
    # whereas list_documents() only retrieves lightweight DocumentReference objects.
    # Expected impact: Faster execution time and lower memory/bandwidth usage,
    # scaling linearly O(n) with collection size.
    docs = get_db().collection("messages").list_documents()

    count = 0
    for doc in docs:
        batch.delete(doc)
        count += 1
        # Firestore batch limit is 500
        if count % 500 == 0:
            batch.commit()
            batch = get_db().batch()
    if count % 500 != 0:
        batch.commit()
    logger.info(f"Cleared {count} messages")

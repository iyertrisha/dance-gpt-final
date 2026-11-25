"""
Optional contextual enrichment at index time: one short document summary prepended to every chunk.

Requires GEMINI_API_KEY when enabled (set CONTEXTUAL_CHUNKING=1). Re-run chunk_and_index.py or
batch_ingest.py after enabling to rebuild LanceDB rows; existing vectors remain unchanged until reindexed.
"""

import os
from pathlib import Path
from typing import List, Tuple

from dotenv import load_dotenv
from openai import OpenAI

_REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_REPO_ROOT / ".env")
load_dotenv()

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
_DEFAULT_MODEL = "gemini-flash-lite-latest"


def _truthy(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).lower() in ("1", "true", "yes", "on")


def _client() -> Tuple[OpenAI, str]:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is required for contextual chunking")
    model = os.environ.get("GEMINI_MODEL", _DEFAULT_MODEL)
    return OpenAI(api_key=key, base_url=GEMINI_BASE_URL), model


def document_context_header(full_text: str, max_doc_chars: int = 8000) -> str:
    """
    One LLM call per document: 1–2 sentences placing the syllabus material in context.
    """
    if not _truthy("CONTEXTUAL_CHUNKING", "0"):
        return ""
    excerpt = (full_text or "").strip()[:max_doc_chars]
    if len(excerpt) < 80:
        return ""

    client, model = _client()
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": (
                    "You are indexing Bharatanatyam Gandharva exam study materials.\n\n"
                    f"Document excerpt:\n{excerpt}\n\n"
                    "Write exactly 1–2 short sentences summarizing what this document covers "
                    "(topics, level, purpose). Output only those sentences, no labels."
                ),
            }
        ],
        temperature=0.2,
        max_tokens=120,
    )
    header = (resp.choices[0].message.content or "").strip()
    return header


def enrich_chunks_for_indexing(full_text: str, raw_chunks: List[str]) -> List[str]:
    """
    If CONTEXTUAL_CHUNKING=1, prepend the same document header to each chunk; otherwise return raw_chunks.
    """
    if not raw_chunks:
        return raw_chunks
    if not _truthy("CONTEXTUAL_CHUNKING", "0"):
        return raw_chunks
    header = document_context_header(full_text)
    if not header:
        return raw_chunks
    return [f"{header}\n\n{c}" for c in raw_chunks]

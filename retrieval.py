import os

from embeddings import embed_text
from index_store import get_index
from vector_store import load_index, search

# Used when TOP_K or MIN_SCORE are not set (local runs, tests); on AWS they come from SSM
DEFAULT_TOP_K = 3
DEFAULT_MIN_SCORE = 0.25


def has_relevant_context(chunks: list[dict]) -> bool:
    # Read on every call, so a new value from SSM (or a test) takes effect; SSM stores text, hence float()
    min_score = float(os.environ.get("MIN_SCORE", DEFAULT_MIN_SCORE))
    return bool(chunks) and chunks[0]["score"] >= min_score

def retrieve(question: str, index_dir: str, bucket: str | None = None, k: int | None = None) -> list[dict]:
    # A k passed by the caller wins; otherwise TOP_K from the environment (text, hence int()), else 3
    if k is None:
        k = int(os.environ.get("TOP_K", DEFAULT_TOP_K))
    if bucket:
        index, chunks = get_index(bucket)
    else:
        index, chunks = load_index(index_dir)
    query_vector = embed_text(question)
    return search(index, chunks, query_vector, k)
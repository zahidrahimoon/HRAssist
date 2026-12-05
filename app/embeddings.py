"""
Text embeddings for the retriever's semantic (meaning-based) ranking.
  - local (default): BAAI/bge-small-en-v1.5 via fastembed (ONNX, CPU, about 65 MB, no API).
Returns None whenever embeddings are unavailable, so callers fall back to lexical search.
"""
import logging
from typing import List, Optional

import numpy as np

from app.config import CACHE_DIR, EMBEDDING_MODEL, EMBEDDING_PROVIDER

logger = logging.getLogger("hrassist.embeddings")

_local_model = None


def embeddings_available() -> bool:
    return EMBEDDING_PROVIDER == "local"


def _embed_local(texts: List[str], task_type: str) -> Optional[np.ndarray]:
    global _local_model
    try:
        if _local_model is None:
            from fastembed import TextEmbedding
            _local_model = TextEmbedding(EMBEDDING_MODEL, cache_dir=str(CACHE_DIR / "fastembed"))
        embed = _local_model.query_embed if task_type == "RETRIEVAL_QUERY" else _local_model.passage_embed
        matrix = np.array(list(embed(texts)), dtype=np.float32)
    except Exception as exc:
        logger.error(f"Local embedding model unavailable ({exc}); using lexical retrieval only.")
        return None
    return matrix / np.clip(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12, None)


def embed_texts(texts: List[str], task_type: str) -> Optional[np.ndarray]:
    """
    Returns an L2-normalised (len(texts), dim) matrix, or None if the local model is unavailable.
    task_type is "RETRIEVAL_DOCUMENT" for policy chunks and "RETRIEVAL_QUERY" for questions.
    """
    if not texts or not embeddings_available():
        return None
    return _embed_local(texts, task_type)

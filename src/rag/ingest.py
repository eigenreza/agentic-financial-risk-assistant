"""
RAG ingestion pipeline: load documents, split into chunks, embed, store in FAISS.

The index is written to data/processed/faiss_index/ and reused across runs. A
fingerprint of the source documents is stored with it, so a changed document
triggers a rebuild on the next load.
Run `python -m src.rag.ingest` to build the index ahead of time.
"""

import hashlib
import json
import logging
import re
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from src.rag.documents import get_available_documents

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).parent.parent.parent
_INDEX_DIR = _PROJECT_ROOT / "data" / "processed" / "faiss_index"
_INDEX_PATH = _INDEX_DIR / "index.faiss"
_CHUNKS_PATH = _INDEX_DIR / "chunks.json"
_FINGERPRINT_PATH = _INDEX_DIR / "fingerprint.txt"

_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
_CHUNK_SIZE = 500       # approximate characters per chunk, without its headings


def _split_text(text: str, source: str, chunk_size: int = _CHUNK_SIZE) -> list[dict]:
    """
    Split a markdown document into chunks of whole lines.

    Every chunk starts with the headings it belongs to, so it can be found and
    understood on its own. A table that is split repeats its header row, so a
    value never loses its column name.
    """
    chunks: list[dict] = []
    headings: dict[int, str] = {}
    buffer: list[str] = []
    table: list[str] = []
    in_code = False

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            path = " > ".join(headings[level] for level in sorted(headings))
            chunks.append({"text": f"{path}\n{body}".strip(), "source": source})
        buffer.clear()

    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        heading = None if in_code else re.match(r"(#+)\s+(.*)", line)
        if heading:
            flush()
            level = len(heading[1])
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = heading[2]
            table = []
            continue
        if line.strip() == "---":
            continue

        is_row = line.startswith("|") and not in_code
        table = [*table, line] if is_row else []
        size = sum(len(kept) + 1 for kept in buffer)
        if buffer and not in_code and size + len(line) > chunk_size:
            flush()
            if len(table) > 2:
                buffer.extend(table[:2])
        buffer.append(line)

    flush()
    return chunks


def _load_model() -> SentenceTransformer:
    return SentenceTransformer(_EMBEDDING_MODEL)


def _fingerprint(chunks: list[dict]) -> str:
    """Hash of everything that determines the index content."""
    payload = json.dumps([_EMBEDDING_MODEL, chunks], sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _cached_index_is_current(fingerprint: str) -> bool:
    return (
        _INDEX_PATH.exists()
        and _CHUNKS_PATH.exists()
        and _FINGERPRINT_PATH.exists()
        and _FINGERPRINT_PATH.read_text(encoding="utf-8").strip() == fingerprint
    )


def build_index(force_rebuild: bool = False) -> tuple[faiss.Index, list[dict]]:
    """
    Build (or load) the FAISS index from all available RAG documents.

    Returns:
        (faiss_index, chunks) where chunks[i] corresponds to index vector i.
    """
    docs = get_available_documents()
    if not docs:
        raise RuntimeError("No RAG documents available. Check docs/ and data/ directories.")

    all_chunks: list[dict] = []
    for name, path, _desc in docs:
        all_chunks.extend(_split_text(path.read_text(encoding="utf-8"), source=name))
    fingerprint = _fingerprint(all_chunks)

    if not force_rebuild and _cached_index_is_current(fingerprint):
        logger.info("Loading existing FAISS index from %s", _INDEX_DIR)
        index = faiss.read_index(str(_INDEX_PATH))
        with open(_CHUNKS_PATH, encoding="utf-8") as f:
            chunks = json.load(f)
        return index, chunks

    logger.info("Building FAISS index from source documents")
    _INDEX_DIR.mkdir(parents=True, exist_ok=True)

    model = _load_model()
    texts = [c["text"] for c in all_chunks]
    embeddings = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
    embeddings = np.array(embeddings, dtype="float32")

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)   # inner product on normalised vectors = cosine similarity
    index.add(embeddings)

    faiss.write_index(index, str(_INDEX_PATH))
    with open(_CHUNKS_PATH, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)
    _FINGERPRINT_PATH.write_text(fingerprint, encoding="utf-8")

    logger.info("FAISS index built: %d vectors, dim=%d", len(all_chunks), dim)
    return index, all_chunks


def rebuild_index() -> tuple[faiss.Index, list[dict]]:
    """Force a full index rebuild, discarding any cached index."""
    return build_index(force_rebuild=True)


if __name__ == "__main__":
    build_index()

"""Tests that the cached RAG index follows the source documents."""

import numpy as np
import pytest

from src.rag import ingest


class _FakeModel:
    def encode(self, texts, **_kwargs):
        rng = np.random.default_rng(len(texts))
        return rng.random((len(texts), 8))


@pytest.fixture
def document(tmp_path, monkeypatch):
    """One RAG document and an empty index directory, with a counting model."""
    path = tmp_path / "doc.md"
    path.write_text("Original text.", encoding="utf-8")
    index_dir = tmp_path / "index"
    monkeypatch.setattr(ingest, "_INDEX_DIR", index_dir)
    monkeypatch.setattr(ingest, "_INDEX_PATH", index_dir / "index.faiss")
    monkeypatch.setattr(ingest, "_CHUNKS_PATH", index_dir / "chunks.json")
    monkeypatch.setattr(ingest, "_FINGERPRINT_PATH", index_dir / "fingerprint.txt")
    monkeypatch.setattr(ingest, "get_available_documents", lambda: [("doc", path, "")])
    loads = []
    monkeypatch.setattr(ingest, "_load_model", lambda: loads.append(1) or _FakeModel())
    return path, loads


def test_unchanged_documents_reuse_the_index(document):
    _path, loads = document
    ingest.build_index()
    _index, chunks = ingest.build_index()
    assert len(loads) == 1
    assert chunks[0]["text"] == "Original text."


def test_changed_document_triggers_a_rebuild(document):
    path, loads = document
    ingest.build_index()
    path.write_text("Updated text.", encoding="utf-8")
    _index, chunks = ingest.build_index()
    assert len(loads) == 2
    assert chunks[0]["text"] == "Updated text."


def test_index_without_fingerprint_is_rebuilt(document):
    _path, loads = document
    ingest.build_index()
    ingest._FINGERPRINT_PATH.unlink()
    ingest.build_index()
    assert len(loads) == 2


def test_chunks_carry_their_headings():
    text = "# Doc\n\nIntro.\n\n## Part A\n\nText A.\n\n### Detail\n\nText D.\n\n## Part B\n\nText B."
    chunks = [chunk["text"] for chunk in ingest._split_text(text, "doc")]
    assert chunks == [
        "Doc\nIntro.",
        "Doc > Part A\nText A.",
        "Doc > Part A > Detail\nText D.",
        "Doc > Part B\nText B.",
    ]


def test_split_table_repeats_its_header():
    header = ["| Name | Value |", "|---|---|"]
    rows = [f"| item {i} | {i} |" for i in range(40)]
    chunks = ingest._split_text("\n".join(["# Doc", *header, *rows]), "doc", chunk_size=200)
    assert len(chunks) > 2
    for chunk in chunks:
        assert chunk["text"].splitlines()[1:3] == header
    kept = [line for c in chunks for line in c["text"].splitlines() if "item" in line]
    assert kept == rows


def test_code_comments_are_not_headings():
    text = "# Doc\n\n```bash\n# a comment\nrun\n```"
    (chunk,) = ingest._split_text(text, "doc")
    assert chunk["text"].splitlines() == ["Doc", "```bash", "# a comment", "run", "```"]

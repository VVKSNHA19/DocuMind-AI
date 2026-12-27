from unittest.mock import patch
import math

import pytest

from app.documind_next.config import Config, remote_allowed
from app.documind_next.embeddings import embed, cosine
from app.documind_next.retrieval import Chunk, bm25, rrf, search
from app.documind_next.answer import answer


CORPUS = [
    Chunk("a", "1"*64, "policy.txt", None, "Employees must submit travel receipts within 14 days."),
    Chunk("b", "2"*64, "security.txt", None, "Passwords must never be shared. Enable MFA."),
    Chunk("c", "3"*64, "invoice.txt", None, "Invoices have a 30 day payment term."),
]


def test_embedding_dimension_and_norm():
    v = embed("travel receipts", Config())
    assert len(v) == 1024
    assert math.isclose(sum(x*x for x in v), 1)


def test_embedding_deterministic():
    assert embed("travel receipts", Config()) == embed("travel receipts", Config())


def test_embedding_self_similarity():
    v = embed("travel receipts", Config())
    assert cosine(v, v) == pytest.approx(1)


def test_blank_embedding():
    with pytest.raises(ValueError):
        embed("", Config())


def test_bm25():
    assert bm25("travel receipts", CORPUS)[0][0] == "a"


def test_rrf():
    assert rrf([("a", 2), ("b", 1)], [("a", 1), ("c", 1)])[0][0] == "a"


@pytest.mark.parametrize("method", ["bm25", "dense", "hybrid"])
def test_retrieval(method):
    hits = search("travel receipts", CORPUS, Config(), 2, method)
    assert hits[0]["chunk_id"] == "a"


def test_grounded_extractive_answer():
    hits = search("travel receipts", CORPUS, Config(), 2)
    result = answer("travel receipts", hits, Config())
    assert "14 days" in result["answer"]
    assert result["citations"][0]["chunk_id"] == "a"


def test_no_evidence():
    result = answer("unknown", [], Config())
    assert not result["grounded"]
    assert result["citations"] == []


def test_blank_query():
    with pytest.raises(ValueError):
        search("!!!", CORPUS, Config())


def test_remote_guard(monkeypatch):
    monkeypatch.delenv("DOCUMIND_ALLOW_REMOTE_CALLS", raising=False)
    with pytest.raises(RuntimeError):
        remote_allowed()
    with pytest.raises(RuntimeError):
        embed("test", Config(embedding="bedrock"))


def test_index_requires_cloud():
    from app.documind_next.retrieval import index_chunks
    with pytest.raises(ValueError):
        index_chunks(CORPUS, Config())

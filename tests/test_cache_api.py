from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.main import app
from app.database.session import get_db
from app.cache.redis_cache import get_cache
from app.cache.memory_cache import MemoryCache


DOCUMENT_ID = "a" * 64
BASE = "/api/v1/documents"


def test_metadata_cache_hit(monkeypatch):
    from app.api import documents

    cache = MemoryCache()
    record = Mock()
    repo = Mock()
    repo.get_document.return_value = record

    monkeypatch.setattr(
        documents,
        "DocumentRepository",
        lambda db: repo,
    )

    monkeypatch.setattr(
        documents,
        "serialize_document",
        lambda record: {
            "document_id": DOCUMENT_ID,
            "filename": "test.txt",
        },
    )

    previous = app.dependency_overrides.copy()

    app.dependency_overrides[get_db] = lambda: Mock()
    app.dependency_overrides[get_cache] = lambda: cache

    try:
        with TestClient(app) as client:
            first = client.get(
                f"{BASE}/{DOCUMENT_ID}"
            )
            second = client.get(
                f"{BASE}/{DOCUMENT_ID}"
            )

        assert first.status_code == 200
        assert second.status_code == 200
        assert first.json() == second.json()
        assert repo.get_document.call_count == 1

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_chunk_cache_hit(monkeypatch):
    from app.api import documents

    cache = MemoryCache()
    repo = Mock()
    repo.document_exists.return_value = True
    repo.get_chunks.return_value = []

    monkeypatch.setattr(
        documents,
        "DocumentRepository",
        lambda db: repo,
    )

    previous = app.dependency_overrides.copy()

    app.dependency_overrides[get_db] = lambda: Mock()
    app.dependency_overrides[get_cache] = lambda: cache

    try:
        with TestClient(app) as client:
            first = client.get(
                f"{BASE}/{DOCUMENT_ID}/chunks"
            )
            second = client.get(
                f"{BASE}/{DOCUMENT_ID}/chunks"
            )

        assert first.status_code == 200
        assert second.status_code == 200
        assert first.json() == second.json()
        assert repo.get_chunks.call_count == 1

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)

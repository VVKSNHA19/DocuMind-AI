import pytest

from fastapi import HTTPException

from app.cache.memory_cache import MemoryCache
from app.cache.cache_aside import get_or_load


def test_cache_miss():
    cache = MemoryCache()

    result = get_or_load(
        cache, "document:1",
        lambda: {"name": "sample"}
    )

    assert result == {"name": "sample"}
    assert cache.get("document:1") == result


def test_cache_hit():
    cache = MemoryCache()
    cache.set("document:1", {"name": "cached"})

    def loader():
        pytest.fail("Loader called on cache hit")

    assert get_or_load(
        cache, "document:1", loader
    ) == {"name": "cached"}


def test_cache_invalidation():
    cache = MemoryCache()
    cache.set("document:1", {"version": 1})
    cache.delete("document:1")

    result = get_or_load(
        cache, "document:1",
        lambda: {"version": 2}
    )

    assert result == {"version": 2}


def test_cache_isolation():
    first = MemoryCache()
    second = MemoryCache()

    first.set("document:1", {"value": 1})

    assert second.get("document:1") is None


def test_missing_document_not_cached():
    cache = MemoryCache()

    def loader():
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    with pytest.raises(HTTPException) as exc:
        get_or_load(cache, "missing", loader)

    assert exc.value.status_code == 404
    assert cache.get("missing") is None

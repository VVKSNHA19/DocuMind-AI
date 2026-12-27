from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


BASE = "/api/v1/documents"


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def upload_document(client, content=None):
    if content is None:
        content = (
            f"DocuMind AI persistent API test {uuid4()}. "
            "Enterprise document intelligence and retrieval."
        ).encode("utf-8")

    response = client.post(
        f"{BASE}/upload",
        files={
            "file": (
                "persistent_api_test.txt",
                content,
                "text/plain",
            )
        },
    )

    assert response.status_code == 200, response.text

    return response.json()


def test_persistent_upload(client):
    result = upload_document(client)

    assert result["status"] == "processed"
    assert result["storage_status"] == "stored"
    assert result["chunk_count"] >= 1
    assert len(result["document_id"]) == 64


def test_duplicate_upload(client):
    content = (
        f"Duplicate prevention test {uuid4()}"
    ).encode("utf-8")

    first = upload_document(client, content)
    second = upload_document(client, content)

    assert first["storage_status"] == "stored"
    assert second["storage_status"] == "duplicate"

    assert first["document_id"] == second["document_id"]
    assert first["chunk_count"] == second["chunk_count"]


def test_document_metadata_api(client):
    uploaded = upload_document(client)

    document_id = uploaded["document_id"]

    response = client.get(
        f"{BASE}/{document_id}"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["document_id"] == document_id
    assert result["filename"] == "persistent_api_test.txt"


def test_document_chunks_api(client):
    uploaded = upload_document(client)

    response = client.get(
        f"{BASE}/{uploaded['document_id']}/chunks"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["chunk_count"] == uploaded["chunk_count"]
    assert result["chunk_count"] >= 1


def test_document_listing_api(client):
    upload_document(client)

    response = client.get(BASE)

    assert response.status_code == 200
    assert response.json()["count"] >= 1


def test_document_pagination_api(client):
    upload_document(client)
    upload_document(client)

    response = client.get(
        BASE,
        params={"limit": 1, "offset": 0},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_missing_document_api(client):
    response = client.get(
        f"{BASE}/{'0' * 64}"
    )

    assert response.status_code == 404


def test_missing_document_chunks_api(client):
    response = client.get(
        f"{BASE}/{'0' * 64}/chunks"
    )

    assert response.status_code == 404


def test_invalid_pagination_api(client):
    response = client.get(
        BASE,
        params={"limit": 0},
    )

    assert response.status_code == 422


def test_duplicate_chunk_consistency(client):
    content = (
        f"Chunk consistency verification {uuid4()}"
    ).encode("utf-8")

    first = upload_document(client, content)
    second = upload_document(client, content)

    response = client.get(
        f"{BASE}/{first['document_id']}/chunks"
    )

    assert response.status_code == 200

    assert (
        response.json()["chunk_count"]
        == first["chunk_count"]
        == second["chunk_count"]
    )

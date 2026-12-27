import hashlib
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.repository import DocumentRepository


@pytest.fixture
def repository(test_engine):
    with test_engine.connect() as connection:
        database = connection.execute(
            text("SELECT current_database()")
        ).scalar()

        assert database == "documind_test"

        connection.rollback()
        transaction = connection.begin()

        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        try:
            yield DocumentRepository(session)
        finally:
            session.close()

            if transaction.is_active:
                transaction.rollback()


def make_document():
    content = f"DocuMind repository test {uuid4()}"

    document_id = hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()

    chunk_id = hashlib.sha256(
        f"{document_id}:0".encode("utf-8")
    ).hexdigest()

    document = {
        "sha256": document_id,
        "filename": "repository_test.txt",
        "extension": ".txt",
        "size_bytes": len(content.encode("utf-8")),
        "page_count": 1,
        "word_count": len(content.split()),
        "character_count": len(content),
        "requires_ocr": False,
    }

    chunks = [
        {
            "chunk_id": chunk_id,
            "document_id": document_id,
            "chunk_index": 0,
            "filename": document["filename"],
            "page": 1,
            "text": content,
            "start_offset": 0,
            "end_offset": len(content),
            "character_count": len(content),
        }
    ]

    return document, chunks


def test_document_storage(repository):
    document, chunks = make_document()

    result = repository.save_document(
        document, chunks
    )

    assert result["status"] == "stored"
    assert result["chunk_count"] == 1

    assert repository.document_exists(
        document["sha256"]
    )


def test_duplicate_detection(repository):
    document, chunks = make_document()

    first = repository.save_document(
        document, chunks
    )

    second = repository.save_document(
        document, chunks
    )

    assert first["status"] == "stored"
    assert second["status"] == "duplicate"

    assert len(
        repository.get_chunks(document["sha256"])
    ) == 1


def test_document_metadata(repository):
    document, chunks = make_document()

    repository.save_document(document, chunks)

    stored = repository.get_document(
        document["sha256"]
    )

    assert stored is not None
    assert stored.filename == document["filename"]
    assert stored.word_count == document["word_count"]
    assert stored.character_count == document["character_count"]


def test_chunk_retrieval(repository):
    document, chunks = make_document()

    repository.save_document(document, chunks)

    stored_chunks = repository.get_chunks(
        document["sha256"]
    )

    assert len(stored_chunks) == 1
    assert stored_chunks[0].text == chunks[0]["text"]
    assert stored_chunks[0].chunk_index == 0
    assert stored_chunks[0].document_id == document["sha256"]


def test_missing_document(repository):
    missing_id = "0" * 64

    assert repository.get_document(missing_id) is None
    assert not repository.document_exists(missing_id)
    assert repository.get_chunks(missing_id) == []


def test_document_listing(repository):
    document, chunks = make_document()

    repository.save_document(document, chunks)

    documents = repository.list_documents(
        limit=100,
        offset=0,
    )

    assert any(
        item.document_id == document["sha256"]
        for item in documents
    )


def test_document_pagination(repository):
    for _ in range(3):
        document, chunks = make_document()
        repository.save_document(document, chunks)

    first_page = repository.list_documents(
        limit=1,
        offset=0,
    )

    second_page = repository.list_documents(
        limit=1,
        offset=1,
    )

    assert len(first_page) == 1
    assert len(second_page) == 1

    assert (
        first_page[0].document_id
        != second_page[0].document_id
    )


def test_invalid_chunk_rollback(repository):
    document, chunks = make_document()

    chunks[0]["document_id"] = "invalid-document-id"

    with pytest.raises(
        ValueError,
        match="Chunk document ID mismatch",
    ):
        repository.save_document(document, chunks)

    assert not repository.document_exists(
        document["sha256"]
    )

    assert repository.get_chunks(
        document["sha256"]
    ) == []

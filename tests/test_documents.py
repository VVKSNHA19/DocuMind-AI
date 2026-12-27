from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfWriter
from fastapi.testclient import TestClient

from app.main import app
from app.services.document_processor import extract_document
from app.services.chunker import chunk_document


client = TestClient(app)


def test_txt_extraction():
    content = b"DocuMind AI document processing test."
    result = extract_document("sample.txt", content)

    assert result["character_count"] > 0
    assert result["word_count"] > 0
    assert result["requires_ocr"] is False


def test_docx_extraction():
    document = Document()
    document.add_paragraph(
        "DocuMind AI supports intelligent document processing."
    )

    buffer = BytesIO()
    document.save(buffer)

    result = extract_document(
        "sample.docx",
        buffer.getvalue()
    )

    assert result["word_count"] > 0
    assert result["character_count"] > 0


def test_pdf_ocr_detection():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)

    buffer = BytesIO()
    writer.write(buffer)

    result = extract_document(
        "sample.pdf",
        buffer.getvalue()
    )

    assert result["page_count"] == 1
    assert result["requires_ocr"] is True


def test_chunk_generation():
    content = b"Intelligent document retrieval. " * 100

    document = extract_document("sample.txt", content)
    chunks = chunk_document(document)

    assert len(chunks) > 1
    assert all(
        chunk["character_count"] <= 800
        for chunk in chunks
    )


def test_unique_chunk_ids():
    document = extract_document(
        "sample.txt",
        b"Document retrieval test. " * 100
    )

    chunks = chunk_document(document)
    ids = [chunk["chunk_id"] for chunk in chunks]

    assert len(ids) == len(set(ids))


def test_deterministic_chunk_ids():
    document = extract_document(
        "sample.txt",
        b"Deterministic chunk identification. " * 100
    )

    assert chunk_document(document) == chunk_document(document)


def test_invalid_overlap():
    document = extract_document(
        "sample.txt",
        b"Test document."
    )

    with pytest.raises(ValueError):
        chunk_document(document, chunk_size=100, overlap=100)


def test_upload_txt():
    response = client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "sample.txt",
                b"DocuMind AI upload test.",
                "text/plain"
            )
        }
    )

    assert response.status_code == 200
    assert response.json()["status"] == "processed"
    assert response.json()["chunk_count"] >= 1


def test_unsupported_file():
    response = client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "sample.exe",
                b"Invalid file",
                "application/octet-stream"
            )
        }
    )

    assert response.status_code in (400, 415, 422)


def test_missing_file():
    response = client.post(
        "/api/v1/documents/upload"
    )

    assert response.status_code == 422


def test_oversized_file():
    response = client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "large.txt",
                b"x" * (21 * 1024 * 1024),
                "text/plain"
            )
        }
    )

    assert response.status_code == 413

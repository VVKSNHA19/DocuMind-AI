import pytest

from app.providers.aws_mock import (
    mock_s3_storage,
    MockTextract,
    MockBedrock,
    provider_status,
)


def test_mock_s3_upload():
    with mock_s3_storage() as storage:
        result = storage.upload(
            "sample.txt", b"DocuMind AI"
        )
        assert result["mode"] == "mock"
        assert result["size"] == 11


def test_mock_s3_download():
    with mock_s3_storage() as storage:
        content = b"Document retrieval test"
        storage.upload("sample.txt", content)
        assert storage.download("sample.txt") == content


def test_mock_s3_list():
    with mock_s3_storage() as storage:
        storage.upload("a.txt", b"First")
        storage.upload("b.txt", b"Second")
        assert sorted(storage.list_documents()) == [
            "a.txt", "b.txt"
        ]


def test_mock_s3_empty():
    with mock_s3_storage() as storage:
        assert storage.list_documents() == []


def test_mock_textract():
    result = MockTextract().extract_text(
        "Invoice Number: 101\nTotal: 500"
    )
    assert result["line_count"] == 2
    assert result["simulated"] is True
    assert "Invoice Number" in result["text"]


def test_mock_textract_empty():
    result = MockTextract().extract_text("")
    assert result["line_count"] == 0


def test_mock_bedrock():
    result = MockBedrock().generate(
        "What is DocuMind?",
        "DocuMind is a document intelligence platform.",
    )
    assert result["simulated"] is True
    assert "document intelligence" in result["answer"]


def test_mock_bedrock_no_context():
    result = MockBedrock().generate("What is AWS?")
    assert "No context supplied" in result["answer"]


def test_mock_bedrock_empty_prompt():
    with pytest.raises(ValueError):
        MockBedrock().generate("")


def test_provider_status():
    result = provider_status()
    assert result["mode"] == "mock"
    assert result["live_aws_requests"] is False

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings

client = TestClient(app)


def test_aws_status():
    response = client.get("/api/v1/aws/status")
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "mock"
    assert data["live_aws_requests"] is False


def test_s3_demo():
    response = client.post(
        "/api/v1/aws/s3/demo",
        json={
            "filename": "sample.txt",
            "content": "DocuMind storage test",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["verified"] is True
    assert data["retrieved_content"] == "DocuMind storage test"
    assert data["persistent"] is False


def test_s3_invalid_request():
    response = client.post(
        "/api/v1/aws/s3/demo",
        json={"filename": "", "content": ""},
    )
    assert response.status_code == 422


def test_textract_demo():
    response = client.post(
        "/api/v1/aws/textract/demo",
        json={"text": "Invoice: 101\nTotal: 500"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["simulated"] is True
    assert data["line_count"] == 2


def test_textract_empty():
    response = client.post(
        "/api/v1/aws/textract/demo",
        json={"text": ""},
    )
    assert response.status_code == 200
    assert response.json()["line_count"] == 0


def test_bedrock_demo():
    response = client.post(
        "/api/v1/aws/bedrock/demo",
        json={
            "prompt": "What is DocuMind?",
            "context": "DocuMind is a document intelligence platform.",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["simulated"] is True
    assert "document intelligence" in data["answer"]


def test_bedrock_blank_prompt():
    response = client.post(
        "/api/v1/aws/bedrock/demo",
        json={"prompt": "   "},
    )
    assert response.status_code == 422


def test_bedrock_no_context():
    response = client.post(
        "/api/v1/aws/bedrock/demo",
        json={"prompt": "What is AWS?"},
    )
    assert response.status_code == 200
    assert "No context supplied" in response.json()["answer"]


def test_aws_non_mock_mode_blocked(monkeypatch):
    monkeypatch.setattr(settings, "aws_mode", "live")
    response = client.get("/api/v1/aws/status")
    assert response.status_code == 503

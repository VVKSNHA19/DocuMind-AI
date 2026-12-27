from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_homepage():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["message"] == "Welcome to DocuMind AI"


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_mock_aws_mode():
    response = client.get("/health")
    assert response.json()["aws_mode"] == "mock"


def test_application_status():
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    assert response.json()["api"] == "operational"


def test_cloud_not_connected():
    response = client.get("/api/v1/status")
    assert response.json()["cloud_providers"] == "not_connected"


def test_openapi_schema():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "DocuMind AI"


def test_invalid_endpoint():
    response = client.get("/invalid-endpoint")
    assert response.status_code == 404

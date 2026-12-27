from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.database.session import get_db


def configure_local(monkeypatch):
    for key in ("DOCUMIND_ALLOW_REMOTE_CALLS", "DOCUMIND_API_KEY", "DOCUMIND_REQUIRE_API_KEY",
                "DOCUMIND_TRACING", "DOCUMIND_VISION"):
        monkeypatch.setenv(key, "NO" if key != "DOCUMIND_API_KEY" else "")
    for key, value in {"DOCUMIND_EMBEDDINGS":"hash", "DOCUMIND_VECTORS":"local",
                       "DOCUMIND_GENERATION":"extractive", "DOCUMIND_OCR":"fixture",
                       "DOCUMIND_STORAGE":"local", "DOCUMIND_RERANK":"lexical",
                       "DOCUMIND_DIMENSIONS":"1024"}.items():
        monkeypatch.setenv(key, value)


def test_end_to_end_intelligence(db_session, monkeypatch):
    configure_local(monkeypatch)
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            content = f"Travel receipts are due within 14 days. {uuid4()}".encode()
            r = client.post("/api/v1/documents/upload",
                            files={"file": ("test.txt", content, "text/plain")})
            assert r.status_code == 200, r.text
            did = r.json()["document_id"]
            for route in ("search", "ask"):
                response = client.post(f"/api/v1/intelligence/{route}",
                    json={"query":"Travel receipts", "document_ids":[did]})
                assert response.status_code == 200, response.text
                assert response.json()["hits"][0]["document_id"] == did
            assert "14 days" in response.json()["answer"]
            assert client.post("/api/v1/intelligence/index",json={"document_ids":[did]}).status_code == 400
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_image_fixture(db_session, monkeypatch, tmp_path):
    configure_local(monkeypatch)
    monkeypatch.chdir(tmp_path)
    # Local image files remain in pytest's temporary directory.
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        image = BytesIO()
        Image.new("RGB", (16, 16), "white").save(image, format="PNG")
        with TestClient(app) as client:
            r = client.post("/api/v1/intelligence/images",
                files={"file": ("test.png", image.getvalue(), "image/png")},
                data={"fixture_text":"Synthetic image fixture number 14."})
            assert r.status_code == 200, r.text
            assert r.json()["ocr"] == "fixture"
            assert r.json()["status"] == "stored"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_api_key_guard(monkeypatch):
    configure_local(monkeypatch)
    monkeypatch.setenv("DOCUMIND_API_KEY", "local-test-secret")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/intelligence/status").status_code == 401
        assert client.get("/api/v1/intelligence/status",
                          headers={"X-DocuMind-Key":"local-test-secret"}).status_code == 200

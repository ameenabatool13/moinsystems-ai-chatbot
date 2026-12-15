from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_expected_shape():
    response = client.get("/api/v1/health")
    body = response.json()

    assert response.status_code in (200, 503)
    assert body["app"] == "moin-ai-chatbot"
    assert "database" in body


def test_health_does_not_leak_connection_details():
    response = client.get("/api/v1/health")
    text = response.text.lower()

    assert "password" not in text
    assert "neon.tech" not in text
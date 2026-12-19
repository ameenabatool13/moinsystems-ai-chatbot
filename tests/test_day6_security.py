import pytest
from fastapi.testclient import TestClient

from app.email.service import EmailProviderError, FakeEmailProvider, send_with_retry
from app.email.templates import render_notification
from app.main import app


def test_fake_email_success():
    provider = FakeEmailProvider()
    assert provider.send("lead@example.com", "Lead", "text", "<p>text</p>").startswith("fake-")


def test_transient_failure_retries_then_succeeds(monkeypatch):
    provider = FakeEmailProvider(fail_attempts=1)
    monkeypatch.setattr("app.email.service.time.sleep", lambda _: None)
    assert send_with_retry(provider, "lead@example.com", "Lead", "text", "<p>text</p>").startswith("fake-")


def test_permanent_error_is_not_retried(monkeypatch):
    class Permanent(FakeEmailProvider):
        def send(self, recipient, subject, text, html):
            raise EmailProviderError(transient=False)

    monkeypatch.setattr("app.email.service.time.sleep", lambda _: pytest.fail("permanent errors must not retry"))
    with pytest.raises(EmailProviderError):
        send_with_retry(Permanent(), "lead@example.com", "Lead", "text", "<p>text</p>")


def test_html_and_header_injection_are_neutralized():
    subject, text, html = render_notification({
        "full_name": "<script>alert(1)</script>",
        "email": "test@example.com",
        "visitor_question": "Hello\r\nBcc: victim@example.com",
    })
    assert "\r" not in subject
    assert "\n" not in subject
    assert "<script>" not in html
    assert "Bcc:" not in text


def test_admin_reindex_requires_token():
    assert TestClient(app).post("/api/v1/admin/reindex").status_code == 401


def test_internal_notification_requires_token():
    response = TestClient(app).post(
        "/api/v1/lead-notification",
        json={"lead_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert response.status_code == 401


def test_cors_disallows_unconfigured_origin():
    response = TestClient(app).get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_body_limit_rejects_oversized_content():
    response = TestClient(app).post(
        "/api/v1/chat/messages",
        content=b"x" * 2_000_000,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413

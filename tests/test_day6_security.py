import smtplib
import socket
import ssl
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.email.service import EmailProviderError, FakeEmailProvider, send_with_retry
from app.email.templates import render_notification
from app.main import app


def _limited_app(monkeypatch, **overrides):
    import app.main as main_module

    values = {
        "app_env": "local",
        "allowed_origins": ["https://approved.example"],
        "max_request_body_bytes": 4096,
        "rate_limit_chat": "1/minute",
        "rate_limit_lead": "1/minute",
        "rate_limit_ip": "100/minute",
        "trusted_proxy": False,
    }
    values.update(overrides)
    monkeypatch.setattr(main_module, "get_settings", lambda: SimpleNamespace(**values))
    return main_module.create_app()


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
        "visitor_question": "Hello\r\nTo: support@example.com From: visitor",
    })
    assert "\r" not in subject
    assert "\n" not in subject
    assert "<script>" in subject
    assert "<script>" not in html
    assert "Visitor question: Hello  To: support@example.com From: visitor" in text
    assert "\r" not in text


@pytest.mark.parametrize(
    ("smtp_code", "transient"),
    [(421, True), (450, True), (535, False), (550, False)],
)
def test_smtp_response_status_classification(monkeypatch, smtp_code, transient):
    import smtplib

    import app.email.service as service

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def starttls(self):
            raise smtplib.SMTPResponseException(smtp_code, b"failure")

    monkeypatch.setattr(service, "get_settings", lambda: type("Settings", (), {
        "smtp_host": "localhost", "smtp_port": 587, "smtp_timeout_seconds": 1,
        "smtp_use_tls": True, "smtp_username": "", "smtp_from": "noreply@example.com",
    })())
    monkeypatch.setattr(service.smtplib, "SMTP", FakeSMTP)
    with pytest.raises(EmailProviderError) as error:
        service.SMTPEmailProvider().send("a@example.com", "subject", "text", "<p>text</p>")
    assert error.value.transient is transient


@pytest.mark.parametrize(
    "network_error",
    [TimeoutError, ConnectionError, socket.gaierror, ssl.SSLError, smtplib.SMTPServerDisconnected],
)
def test_smtp_network_failures_are_transient(monkeypatch, network_error):
    import app.email.service as service

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def starttls(self):
            raise network_error("connection failed")

    monkeypatch.setattr(service, "get_settings", lambda: type("Settings", (), {
        "smtp_host": "localhost", "smtp_port": 587, "smtp_timeout_seconds": 1,
        "smtp_use_tls": True, "smtp_username": "", "smtp_from": "noreply@example.com",
    })())
    monkeypatch.setattr(service.smtplib, "SMTP", FakeSMTP)
    with pytest.raises(EmailProviderError) as error:
        service.SMTPEmailProvider().send("a@example.com", "subject", "text", "<p>text</p>")
    assert error.value.transient is True


def test_smtp_returns_message_id(monkeypatch):
    import app.email.service as service

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            self.message = None
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def starttls(self):
            pass
        def send_message(self, message):
            self.message = message

    smtp = FakeSMTP()
    monkeypatch.setattr(service, "get_settings", lambda: type("Settings", (), {
        "smtp_host": "localhost", "smtp_port": 587, "smtp_timeout_seconds": 1,
        "smtp_use_tls": True, "smtp_username": "", "smtp_from": "noreply@example.com",
    })())
    monkeypatch.setattr(service.smtplib, "SMTP", lambda *args, **kwargs: smtp)
    result = service.SMTPEmailProvider().send("a@example.com", "subject", "text", "<p>text</p>")
    assert result == smtp.message["Message-ID"]
    assert result.startswith("<") and result.endswith(">")


def test_unexpected_provider_exception_is_wrapped():
    class BrokenProvider(FakeEmailProvider):
        def send(self, recipient, subject, text, html):
            raise RuntimeError("private provider detail")

    with pytest.raises(EmailProviderError) as error:
        send_with_retry(BrokenProvider(), "a@example.com", "subject", "text", "html")
    assert error.value.transient is False
    assert "private provider detail" not in str(error.value)


def test_admin_reindex_requires_token():
    assert TestClient(app).post("/api/v1/admin/reindex").status_code == 401


def test_admin_reindex_returns_not_implemented_after_authentication():
    from app.core.security import require_admin_token

    app.app.dependency_overrides[require_admin_token] = lambda: None
    try:
        response = TestClient(app).post("/api/v1/admin/reindex")
    finally:
        app.app.dependency_overrides.clear()
    assert response.status_code == 501
    assert response.json()["detail"] == "Live reindex is not implemented."


def test_internal_notification_requires_token():
    response = TestClient(app).post(
        "/api/v1/lead-notification",
        json={"lead_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert response.status_code == 401


def test_internal_notification_token_is_separate_from_app_secret(monkeypatch):
    import app.core.security as security

    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(app_secret="s" * 32, internal_token="internal-only"),
    )
    with pytest.raises(HTTPException) as error:
        security.require_internal_token("s" * 32)
    assert error.value.status_code == 401
    assert security.require_internal_token("internal-only") is None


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


def test_rate_limit_has_cors_and_retry_after(monkeypatch):
    client = TestClient(_limited_app(monkeypatch), raise_server_exceptions=False)
    headers = {"Origin": "https://approved.example"}
    body = {"session_token": "per-session-rate-token", "message": "test"}
    first = client.post("/api/v1/chat/messages", json=body, headers=headers)
    second = client.post("/api/v1/chat/messages", json=body, headers=headers)
    assert first.status_code != 429
    assert second.status_code == 429
    assert second.headers["access-control-allow-origin"] == "https://approved.example"
    assert int(second.headers["retry-after"]) >= 1


def test_lead_capture_has_a_per_session_limit(monkeypatch):
    client = TestClient(
        _limited_app(monkeypatch, rate_limit_ip="100/minute", rate_limit_lead="1/minute"),
        raise_server_exceptions=False,
    )
    body = {"session_token": "per-session-lead-token"}
    first = client.post("/api/v1/lead-capture", json=body)
    second = client.post("/api/v1/lead-capture", json=body)
    assert first.status_code != 429
    assert second.status_code == 429


def test_cors_allows_only_configured_origins(monkeypatch):
    client = TestClient(_limited_app(monkeypatch), raise_server_exceptions=False)
    approved = client.get(
        "/api/v1/health",
        headers={"Origin": "https://approved.example"},
    )
    unapproved = client.get(
        "/api/v1/health",
        headers={"Origin": "https://unapproved.example"},
    )
    assert approved.headers.get("access-control-allow-origin") == "https://approved.example"
    assert "access-control-allow-origin" not in unapproved.headers


def test_malformed_content_length_returns_400_with_cors(monkeypatch):
    client = TestClient(_limited_app(monkeypatch), raise_server_exceptions=False)
    response = client.post(
        "/api/v1/chat/messages",
        content=b"{}",
        headers={
            "Origin": "https://approved.example",
            "Content-Type": "application/json",
            "Content-Length": "not-a-number",
        },
    )
    assert response.status_code == 400
    assert response.headers["access-control-allow-origin"] == "https://approved.example"


def test_long_message_validation_response_is_small_sanitized_and_has_cors(monkeypatch):
    client = TestClient(
        _limited_app(monkeypatch, max_request_body_bytes=10000),
        raise_server_exceptions=False,
    )
    message = "x" * 5000
    response = client.post(
        "/api/v1/chat/messages",
        json={"session_token": "long-message-session-token", "message": message},
        headers={"Origin": "https://approved.example"},
    )
    assert response.status_code == 422
    assert len(response.content) < 1024
    assert message.encode() not in response.content
    assert response.headers["access-control-allow-origin"] == "https://approved.example"
    errors = response.json()["detail"]
    assert errors
    assert all(set(error) == {"loc", "msg"} for error in errors)
    assert all(isinstance(error["loc"], list) and isinstance(error["msg"], str) for error in errors)


def test_empty_message_validation_response_is_422(monkeypatch):
    client = TestClient(
        _limited_app(monkeypatch, max_request_body_bytes=10000),
        raise_server_exceptions=False,
    )
    response = client.post(
        "/api/v1/chat/messages",
        json={"session_token": "empty-message-session-token", "message": ""},
        headers={"Origin": "https://approved.example"},
    )
    assert response.status_code == 422
    assert response.headers["access-control-allow-origin"] == "https://approved.example"
    assert all(set(error) == {"loc", "msg"} for error in response.json()["detail"])


def test_streamed_body_is_limited(monkeypatch):
    client = TestClient(
        _limited_app(monkeypatch, max_request_body_bytes=5),
        raise_server_exceptions=False,
    )
    response = client.post(
        "/api/v1/chat/messages",
        content=iter([b"1234", b"5678"]),
        headers={
            "Origin": "https://approved.example",
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == "https://approved.example"


def test_cors_wraps_unhandled_500_response(monkeypatch):
    asgi_app = _limited_app(monkeypatch)
    asgi_app.app.get("/test-unhandled-error")(
        lambda: (_ for _ in ()).throw(RuntimeError("failure"))
    )
    client = TestClient(asgi_app, raise_server_exceptions=False)
    response = client.get(
        "/test-unhandled-error",
        headers={"Origin": "https://approved.example"},
    )
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "https://approved.example"


def test_forwarded_ip_is_used_only_when_proxy_is_trusted(monkeypatch):
    body = {"session_token": "same-session-token", "message": "test"}
    headers = {"X-Forwarded-For": "198.51.100.1"}

    untrusted = TestClient(
        _limited_app(
            monkeypatch,
            rate_limit_ip="1/minute",
            rate_limit_chat="100/minute",
            trusted_proxy=False,
        ),
        raise_server_exceptions=False,
    )
    assert untrusted.post("/api/v1/chat/messages", json=body, headers=headers).status_code != 429
    headers["X-Forwarded-For"] = "203.0.113.1"
    assert untrusted.post("/api/v1/chat/messages", json=body, headers=headers).status_code == 429

    trusted = TestClient(
        _limited_app(
            monkeypatch,
            rate_limit_ip="1/minute",
            rate_limit_chat="100/minute",
            trusted_proxy=True,
        ),
        raise_server_exceptions=False,
    )
    headers["X-Forwarded-For"] = "192.0.2.1, 198.51.100.1"
    assert trusted.post("/api/v1/chat/messages", json=body, headers=headers).status_code != 429
    headers["X-Forwarded-For"] = "203.0.113.77, 198.51.100.1"
    assert trusted.post("/api/v1/chat/messages", json=body, headers=headers).status_code == 429
    headers["X-Forwarded-For"] = "192.0.2.1, 198.51.100.2"
    assert trusted.post("/api/v1/chat/messages", json=body, headers=headers).status_code != 429


def test_request_logs_one_json_line_without_visitor_data(monkeypatch):
    import json
    import logging
    from logging import Handler

    records = []

    class CaptureRequestLogs(Handler):
        def emit(self, record):
            records.append(record)

    request_logger = logging.getLogger("app.request")
    handler = CaptureRequestLogs()
    request_logger.addHandler(handler)
    try:
        response = TestClient(app).get("/api/v1/health")
    finally:
        request_logger.removeHandler(handler)

    assert response.status_code in {200, 503}
    request_records = [
        json.loads(record.getMessage())
        for record in records
        if record.name == "app.request"
        and json.loads(record.getMessage()).get("path") == "/api/v1/health"
    ]
    assert len(request_records) == 1
    record = request_records[0]
    assert {
        "request_id",
        "path",
        "status",
        "latency_ms",
        "intent",
        "retrieval_count",
        "tool_outcome",
    }.issubset(record)
    assert record["status"] == response.status_code
    assert record["latency_ms"] >= 0
    serialized_lines = "\n".join(record.getMessage() for record in records)
    assert "message text" not in serialized_lines.lower()
    assert "visitor@example.com" not in serialized_lines
    assert "03001234567" not in serialized_lines


def test_gitignore_is_utf8_without_bom():
    from pathlib import Path

    gitignore = Path(__file__).resolve().parents[1] / ".gitignore"
    assert not gitignore.read_bytes().startswith(b"\xef\xbb\xbf")

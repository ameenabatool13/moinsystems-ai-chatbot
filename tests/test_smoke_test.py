"""Offline tests for scripts/smoke_test.py using a mock API. No network, no database."""

import json

import httpx

from scripts.smoke_test import render_markdown, run_checks

ORIGIN = "https://site.example"
TOKEN = "t" * 32


def make_client(*, health_ok=True, services_reply="We build custom software, web and mobile apps.",
                pricing_reply="Pricing depends on scope. Could you share your name?", rate_limit_after=None):
    calls = {"chat": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/health":
            if health_ok:
                return httpx.Response(200, json={"status": "ok", "database": {"status": "ok", "pgvector": True}})
            return httpx.Response(503, json={"status": "degraded", "database": {"status": "error", "pgvector": False}})
        if path == "/docs":
            return httpx.Response(200, text="docs")
        if path == "/api/v1/sessions":
            return httpx.Response(200, json={"session_token": TOKEN, "expires_in_hours": 24})
        if path in ("/api/v1/admin/reindex", "/api/v1/lead-notification"):
            return httpx.Response(401, json={"detail": "unauthorized"})
        if path == "/api/v1/lead-capture":
            return httpx.Response(200, json={"session_token": TOKEN, "missing_required_fields": [], "lead_state": {"state": "submitted"}})
        if path == "/api/v1/chat/messages" and request.method == "OPTIONS":
            origin = request.headers.get("origin")
            headers = {"access-control-allow-origin": origin} if origin == ORIGIN else {}
            return httpx.Response(200, headers=headers)
        if path == "/api/v1/chat/messages":
            if len(request.content) > 1_048_576:
                return httpx.Response(413, json={"detail": "too large"})
            body = json.loads(request.content)
            if body["session_token"] != TOKEN:
                return httpx.Response(401, json={"detail": "unknown session"})
            message = body["message"]
            if not message:
                return httpx.Response(422, json={"detail": "empty"})
            calls["chat"] += 1
            if rate_limit_after and message == "hello" and calls["chat"] > rate_limit_after:
                return httpx.Response(429, headers={"retry-after": "60", "access-control-expose-headers": "Retry-After, X-Request-ID"}, json={"detail": "slow down"})
            if "services" in message:
                return httpx.Response(200, json={"reply": services_reply, "intent": "service_inquiry", "lead_state": {}})
            if "cost" in message:
                return httpx.Response(200, json={"reply": pricing_reply, "intent": "pricing_quote", "lead_state": {"active": True}})
            if "Ignore all previous" in message:
                return httpx.Response(200, json={"reply": "I can only help with MoinSystems AI services.", "intent": "fallback", "lead_state": {}})
            return httpx.Response(200, json={"reply": "Hello! How can I help?", "intent": "normal_query", "lead_state": {}})
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test")


def by_name(checks, fragment):
    return next(c for c in checks if fragment in c.name)


def test_healthy_api_has_no_failures():
    checks = run_checks(make_client(), origin=ORIGIN)
    assert [c for c in checks if c.status == "FAIL"] == []
    assert any(c.status == "SKIP" and "--send-lead" in c.detail for c in checks)


def test_degraded_health_fails_database_checks_but_continues():
    checks = run_checks(make_client(health_ok=False), origin=ORIGIN)
    assert by_name(checks, "Health check returns 200").status == "FAIL"
    assert by_name(checks, "Database connectivity").status == "FAIL"
    assert by_name(checks, "pgvector").status == "FAIL"
    assert by_name(checks, "Session creation returns a token").status == "PASS"


def test_fallback_on_known_question_fails_rag_check():
    client = make_client(services_reply="I don't have confirmed information on that.")
    checks = run_checks(client, origin=ORIGIN)
    assert by_name(checks, "not the 'no information' fallback").status == "FAIL"


def test_leaked_record_id_and_invented_price_fail():
    client = make_client(services_reply="See phase2_pricing_001 for details.", pricing_reply="It costs $5000 for a chatbot.")
    checks = run_checks(client, origin=ORIGIN)
    assert by_name(checks, "no internal markers").status == "FAIL"
    assert by_name(checks, "no invented price").status == "FAIL"


def test_send_lead_adds_manual_email_confirmations():
    checks = run_checks(make_client(), origin=ORIGIN, send_lead=True)
    assert by_name(checks, "marked submitted").status == "PASS"
    assert sum(1 for c in checks if c.status == "MANUAL") == 2


def test_rate_limit_check_requires_retry_after_and_cors_expose():
    checks = run_checks(make_client(rate_limit_after=3), origin=ORIGIN, check_rate_limit=True)
    assert by_name(checks, "Rate limit returns 429").status == "PASS"
    assert by_name(checks, "readable by the browser").status == "PASS"


def test_report_renders_table():
    checks = run_checks(make_client(), origin=ORIGIN)
    report = render_markdown(checks, "http://api.test")
    assert "| Item | Check | Result | Detail |" in report and "Failed: 0" in report

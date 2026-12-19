import pytest
from pydantic import ValidationError

import app.chat.orchestrator as orchestrator_module
from app.api.v1.sessions import InvalidSessionError, load_active_session
from app.chat.orchestrator import ChatOrchestrator
from app.chat.state import LeadState
from app.leads.service import extract_lead_fields, missing_required_fields
from app.leads.validation import LeadCapture, normalize_phone
from app.llm.base import FakeLLMProvider
from app.rag.retriever import RetrievalResult, RetrievedChunk


def test_placeholder_email_rejected():
    with pytest.raises(ValidationError):
        LeadCapture(email="test@test.com")
    with pytest.raises(ValidationError):
        LeadCapture(email="n/a")


def test_phone_normalization():
    assert normalize_phone("+1 (415) 555-2671") == "+1 (415) 555-2671"
    with pytest.raises(ValueError):
        normalize_phone("123456")


def test_valid_lead_persists_over_turns():
    data = extract_lead_fields("My name is Ameen Bashir.")
    data = extract_lead_fields("My email is ameen@example.com", data)
    data = extract_lead_fields("My contact number is +92 300 1234567", data)
    assert missing_required_fields(data) == []
    assert data["full_name"] == "Ameen Bashir"
    assert data["email"] == "ameen@example.com"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("I am interested in a chatbot", None),
        ("I'm looking for an AI agent", None),
        ("My name is Sara Khan and my number is 0300 1234567", "Sara Khan"),
        ("This is Ameen Bashir, email ameen@example.com", "Ameen Bashir"),
        ("I am Sara Khan phone 03001234567", "Sara Khan"),
        ("My name is Sara Khan Ali Malik Smith", None),
        ("My name is sara khan", None),
        ("My name is Here for help", None),
        ("I am Sara Khan today", "Sara Khan"),
        ("I am Interested in a chatbot", None),
        ("I am Looking for an AI agent", None),
        ("I am Not ready", None),
        ("I am Trying to find a vendor", None),
        ("I am A chatbot builder", None),
        ("I am An AI agent", None),
        ("I am The project manager", None),
        ("I am From Lahore", None),
        ("I am In a meeting", None),
        ("I am Ready to help", None),
        ("I am Here to help", None),
        ("I am Wondering about pricing", None),
    ],
)
def test_name_extraction_accepts_only_capitalized_names(message, expected):
    data = extract_lead_fields(message)
    assert data.get("full_name") == expected


def test_unrelated_question_preserves_capture_state(monkeypatch):
    chunk = RetrievedChunk("faq_001", "Services", "services", "We build AI chatbots.", 0.9)
    monkeypatch.setattr(orchestrator_module, "retrieve", lambda *a, **k: RetrievalResult("test", [chunk], [chunk]))
    bot = ChatOrchestrator(FakeLLMProvider("We build AI chatbots."))
    state = LeadState(state="collecting", collected_fields={"full_name"})
    reply, intent, result = bot.handle(
        "session-day5-123456",
        "What technologies do you use?",
        lead_state=state,
        lead_data={"full_name": "Ameen"},
    )
    assert "AI chatbots" in reply
    assert "email" in reply
    assert state.state == "collecting"
    assert "full_name" in state.collected_fields


def test_unknown_session_is_rejected():
    class FakeDB:
        def scalar(self, statement):
            return None

    with pytest.raises(InvalidSessionError):
        load_active_session(FakeDB(), "unknown-session-123456")

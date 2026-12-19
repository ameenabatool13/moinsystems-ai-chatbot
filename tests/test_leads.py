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
    ("message", "expected_name"),
    [
        ("Sara Khan", "Sara Khan"),
        ("ali raza", "Ali Raza"),
        ("my name is ali raza", "Ali Raza"),
        ("Do you build chatbots", None),
        ("interested in a chatbot", None),
        ("I am ready", None),
    ],
)
def test_state_aware_name_extraction(message, expected_name):
    data = extract_lead_fields(message, expected_field="full_name")
    assert data.get("full_name") == expected_name


def test_orchestrator_uses_expected_field_for_plain_name(monkeypatch):
    chunk = RetrievedChunk("faq_001", "Services", "services", "We build AI chatbots.", 0.9)
    monkeypatch.setattr(
        orchestrator_module,
        "retrieve",
        lambda *args, **kwargs: RetrievalResult("test", [chunk], [chunk]),
    )
    bot = ChatOrchestrator(FakeLLMProvider("Answer."))
    _, _, state = bot.handle(
        "session-expected-name-123456",
        "ali raza",
        lead_state=LeadState(state="collecting"),
        lead_data={},
    )
    assert state["missing_fields"] == ["email", "contact_number"]


@pytest.mark.parametrize(
    "message",
    ["0300-1234567", "0300 1234567", "+92 300 1234567"],
)
def test_phone_extraction_preserves_original_format(message):
    data = extract_lead_fields(message)
    assert data["contact_number"] == message


def test_phone_extraction_preserves_leading_parenthesis():
    message = "(021) 3456 7890"
    data = extract_lead_fields(message)
    assert data["contact_number"] == message


@pytest.mark.parametrize(
    ("message", "expected_timeline", "expected_budget"),
    [
        ("I want to start a project", None, None),
        ("How much is the budget for a chatbot?", None, None),
        ("Timeline is 4 weeks", "4 weeks", None),
        ("Timeline: 2-3 months", "2-3 months", None),
        ("We can finish within 6 weeks", "within 6 weeks", None),
        ("The rollout is in 2 months", "in 2 months", None),
        ("Budget is $5,000", None, "$5,000"),
        ("Budget: 5000 USD", None, "5000 USD"),
        ("Estimated cost is 5000-10000 PKR", None, "5000-10000 PKR"),
        ("About 1000-2000 dollars", None, "1000-2000 dollars"),
    ],
)
def test_timeline_and_budget_require_explicit_phrasing(
    message, expected_timeline, expected_budget
):
    data = extract_lead_fields(message)
    assert data.get("timeline") == expected_timeline
    assert data.get("budget_range") == expected_budget


@pytest.mark.parametrize(
    ("message", "expected", "expected_field"),
    [
        ("I am interested in a chatbot", None, None),
        ("I'm looking for an AI agent", None, None),
        ("My name is Sara Khan and my number is 0300 1234567", "Sara Khan", None),
        ("This is Ameen Bashir, email ameen@example.com", None, None),
        ("I am Sara Khan phone 03001234567", "Sara Khan", "full_name"),
        ("My name is Sara Khan Ali Malik Smith", None, None),
        ("My name is sara khan", "Sara Khan", None),
        ("My name is Here for help", None, None),
        ("I am Sara Khan today", "Sara Khan", "full_name"),
        ("I am Interested in a chatbot", None, None),
        ("I am Looking for an AI agent", None, None),
        ("I am Not ready", None, None),
        ("I am Trying to find a vendor", None, None),
        ("I am A chatbot builder", None, None),
        ("I am An AI agent", None, None),
        ("I am The project manager", None, None),
        ("I am From Lahore", None, None),
        ("I am In a meeting", None, None),
        ("I am Ready to help", None, None),
        ("I am Here to help", None, None),
        ("I am Wondering about pricing", None, None),
    ],
)
def test_name_extraction_accepts_only_capitalized_names(
    message, expected, expected_field
):
    data = extract_lead_fields(message, expected_field=expected_field)
    assert data.get("full_name") == expected


@pytest.mark.parametrize(
    ("message", "expected_field", "expected_name"),
    [
        ("I'm Sara", "full_name", "Sara"),
        ("I’m Sara", "full_name", "Sara"),
        ("Im Sara", "full_name", "Sara"),
        ("I'm Sara", None, None),
        ("I’m Sara", None, None),
        ("Im Sara", None, None),
    ],
)
def test_im_name_prefix_is_stripped_and_requires_expected_field(
    message, expected_field, expected_name
):
    data = extract_lead_fields(message, expected_field=expected_field)
    assert data.get("full_name") == expected_name
    if expected_name:
        assert not data["full_name"].upper().startswith("I'M")


@pytest.mark.parametrize(
    "message",
    ["This is great", "I am Pakistani", "I'm happy with the service"],
)
def test_name_phrases_without_expected_field_do_not_set_name(message):
    assert "full_name" not in extract_lead_fields(message)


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

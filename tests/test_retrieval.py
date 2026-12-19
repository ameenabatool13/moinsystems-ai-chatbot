from pathlib import Path

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine
from app.rag.context import build_context
from app.rag.loader import load_jsonl
from app.rag.normalize import normalize
from app.rag.query import build_search_query, needs_history
from app.rag.retriever import RetrievedChunk, prepare_query, retrieve

HISTORY = [
    {"role": "user", "content": "Do you build AI chatbots?"},
    {"role": "assistant", "content": "Yes, we build chatbots for websites."},
]


@pytest.fixture
def retrieval_data_available():
    dataset_path = Path("data/rag_dataset_v2.jsonl")
    if not dataset_path.is_file():
        pytest.skip("RAG retrieval requires data/rag_dataset_v2.jsonl.")
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        pytest.skip("RAG retrieval requires an available database.")


# ---- Query building (no database) ----

def test_follow_up_uses_previous_user_question():
    result = build_search_query("How much does that cost?", HISTORY)
    assert result.startswith("How much does that cost?")
    assert "Do you build AI chatbots?" in result


def test_standalone_question_ignores_history():
    message = "What industries do you serve and how do projects usually start?"
    assert build_search_query(message, HISTORY) == message


def test_no_history_returns_message():
    assert build_search_query("How much does that cost?", None) == "How much does that cost?"


def test_assistant_answers_are_never_added():
    result = build_search_query("What about it?", HISTORY)
    assert "we build chatbots for websites" not in result.lower()


def test_current_message_not_duplicated_when_already_in_history():
    history = HISTORY + [{"role": "user", "content": "How much does that cost?"}]
    result = build_search_query("How much does that cost?", history)
    assert result.count("How much does that cost?") == 1


def test_needs_history_rules():
    assert needs_history("pricing?")
    assert needs_history("Is that included?")
    assert not needs_history("Tell me about your web development services for startups please")


def test_prepare_query_caps_length():
    assert len(prepare_query("word " * 1000)) <= 500


# ---- Context builder (no database) ----

def test_context_drops_duplicates_and_keeps_order():
    chunks = [
        RetrievedChunk("a_001", "A", "services", "We build AI chatbots for websites.", 0.9),
        RetrievedChunk("a_001", "A again", "services", "Other text.", 0.8),
        RetrievedChunk("b_001", "B", "services", "We build AI chatbots for websites.", 0.7),
        RetrievedChunk("c_001", "C", "pricing", "Pricing depends on scope.", 0.6),
    ]
    built = build_context(chunks)
    assert [c.record_id for c in built.chunks] == ["a_001", "c_001"]
    assert built.text.index("[Source 1]") < built.text.index("[Source 2]")


def test_context_is_deterministic():
    chunks = [RetrievedChunk("a_001", "A", "services", "Text one.", 0.9)]
    assert build_context(chunks).text == build_context(chunks).text


def test_empty_chunks_give_empty_context():
    built = build_context([])
    assert built.text == ""
    assert built.chunks == []


def test_context_respects_size_limit():
    chunks = [
        RetrievedChunk(f"r_{i}", f"T{i}", "x", f"unique words number {i} " * 40, 0.9 - i / 100)
        for i in range(10)
    ]
    built = build_context(chunks, max_chars=1000)
    assert len(built.text) <= 1000


# ---- Retriever (needs the database) ----

def test_empty_query_gives_no_context():
    result = retrieve("   ")
    assert result.no_context
    assert result.candidates == []


def test_record_text_finds_itself(retrieval_data_available):
    records, _ = load_jsonl(Path("data/rag_dataset_v2.jsonl"))
    records = [normalize(r) for r in records]
    record = next(r for r in records if prepare_query(r.text) == r.text)
    result = retrieve(record.text, top_k=3, min_score=0.0)
    assert result.candidates[0].record_id == record.id
    assert result.candidates[0].score > 0.99


def test_top_k_is_respected(retrieval_data_available):
    assert len(retrieve("What services do you offer?", top_k=3, min_score=0.0).candidates) == 3


def test_impossible_threshold_returns_no_context(retrieval_data_available):
    result = retrieve("What services do you offer?", min_score=1.01)
    assert result.no_context
    assert result.candidates  # search still found something, the threshold removed it


def test_category_filter_only_returns_that_category(retrieval_data_available):
    result = retrieve("pricing", category="faq", top_k=5, min_score=0.0)
    assert all(c.category == "faq" for c in result.candidates)


@pytest.mark.skipif(
    get_settings().embedding_provider != "fake",
    reason="Unrelated question only scores low with fake vectors; real quality is checked in Step 6",
)
def test_unrelated_question_gives_no_context_in_fake_mode():
    assert retrieve("What is the capital of Australia?").no_context
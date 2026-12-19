from app.rag.context import build_context
from app.rag.query import build_search_query
from app.rag.retriever import RetrievedChunk

history = [
    {"role": "user", "content": "Do you build AI chatbots?"},
    {"role": "assistant", "content": "Yes, we build chatbots for websites."},
]

print("1.", build_search_query("How much does that cost?", history))
print("2.", build_search_query("What industries do you serve and how do projects usually start?", history))
print("3.", build_search_query("How much does that cost?", None))

chunks = [
    RetrievedChunk("a_001", "Chatbots", "services", "We build AI chatbots for websites and support.", 0.82),
    RetrievedChunk("a_001", "Chatbots again", "services", "Same record repeated.", 0.80),
    RetrievedChunk("b_001", "Chatbots copy", "services", "We build AI chatbots for websites and support.", 0.78),
    RetrievedChunk("c_001", "Pricing", "pricing", "Pricing depends on scope and timeline.", 0.70),
]
built = build_context(chunks)
print("\nKept:", [c.record_id for c in built.chunks])
print(built.text)
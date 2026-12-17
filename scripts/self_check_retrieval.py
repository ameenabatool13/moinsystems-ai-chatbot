from pathlib import Path

from app.rag.loader import load_jsonl
from app.rag.normalize import normalize
from app.rag.retriever import MAX_QUERY_CHARS, prepare_query, retrieve

records, _ = load_jsonl(Path("data/rag_dataset_v2.jsonl"))
records = [normalize(r) for r in records]

# Only records whose text fits in the query limit can be sent back unchanged
testable = [r for r in records if prepare_query(r.text) == r.text]
sample = testable[::5]

print(f"{len(testable)} of {len(records)} records fit in {MAX_QUERY_CHARS} characters")
print(f"Testing {len(sample)} of them: each should find itself first with a score near 1.0")

failures = 0
for record in sample:
    result = retrieve(record.text, top_k=1, min_score=0.0)
    top = result.candidates[0] if result.candidates else None
    ok = top is not None and top.record_id == record.id and top.score > 0.99
    failures += 0 if ok else 1
    score = f"{top.score:.3f}" if top else "n/a"
    print(f"  [{'PASS' if ok else 'FAIL'}] {record.id} -> {top.record_id if top else None} ({score})")

print("Result:", "all passed" if failures == 0 else f"{failures} failed")
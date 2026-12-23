# Ingestion Validation Report

- Generated: 2026-12-23T10:17:15+00:00
- Dataset file: rag_dataset_v2.jsonl
- Embedding provider/model: local / BAAI/bge-small-en-v1.5 (384 dimensions)

## Checks

| Check | Result | Detail |
|---|---|---|
| JSONL parses with no errors | PASS | 0 error(s) |
| Chunk count matches dataset | PASS | 99 in DB, 99 in file |
| No duplicate record IDs | PASS | 99 distinct of 99 |
| No null embeddings | PASS | 0 null |
| Vector dimensions match settings | PASS | found [384], expected 384 |
| Required metadata present | PASS | 0 chunk(s) incomplete |
| Dataset version recorded | PASS | v2 (active) |
| HNSW index exists | PASS | ix_knowledge_chunk_embedding_hnsw |
| Similarity query returns the right record | PASS | 10 sampled: company_001->company_001, service_007->service_007, service_017->service_017 ... |

## Warnings

- Records flagged requires_verified_source_material: phase2_portfolio_001, phase2_techstack_001

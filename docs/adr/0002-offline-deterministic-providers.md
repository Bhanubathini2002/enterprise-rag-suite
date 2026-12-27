# ADR-0002: Deterministic local providers behind interfaces
Status: accepted. Tests/demo must run offline with no keys or spend. LLM,
embeddings, reranker, vision/OCR are interfaces; local fakes are deterministic
(concept-aware hashing, extractive answers). Production swaps providers via env
without touching project logic. Honest cost: local quality numbers measure
routing/harness correctness, not model quality.

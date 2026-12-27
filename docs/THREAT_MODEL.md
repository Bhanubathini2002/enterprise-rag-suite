# Threat model

| Threat | Mitigation (implemented) | Production hardening |
|---|---|---|
| Cross-tenant / ACL leakage | Tenant+department filter before scoring on vector, BM25, hierarchy, multimodal paths; tested | IdP group sync, row-level security in Postgres |
| Prompt injection via documents | Retrieved text sanitized/flagged, treated as data; extractive answers | LLM system-prompt isolation, output validation, injection eval set |
| Credential abuse | API-key/JWT auth, per-client rate limiting | SSO/OIDC, per-tenant keys, rotation, audit log |
| Public demo abuse | Demo mode: synthetic data, no keys, ingest+metrics disabled, per-IP rate limit, 16KB body cap, security headers | WAF/CDN rate limits |
| PII in corpus/logs | PII redaction hook at ingestion; logs carry ids/latency, not content | DLP scanning, retention/deletion per tenant |
| Hallucinated regulated answers | CRAG grading + fallback + abstain; Self-RAG reflection gate; citation-mandatory answers | Human review queues, grader calibration set |
| Agent tool misuse | Read-only tool registry, step budget, verification, escalation | Tool allowlists per tenant, approval for write tools |
| Supply chain | Pinned-ish deps, CI tests+lint, no secrets in repo (scanned) | Dependabot, SBOM, image signing |

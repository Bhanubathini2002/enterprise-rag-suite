# Changelog
## Unreleased
- Real-data serving (license-gated): semantic-hr (OPM public domain),
  hybrid-legal (CUAD CC BY 4.0), corrective-support (MultiWOZ Apache-2.0)
  and selfrag-clinical (PubMedQA MIT + research disclaimer) answer from real
  datasets fetched at startup into a persistent cache volume with manifest
  hash verification and per-project synthetic fallback. NC/GPL/NC-ND
  projects stay synthetic with honest badges. Badges/sample
  questions/trace reflect actual serving state; `/ready` carries detail.
## 0.1.0 — 2026-12-27
- 10 aligned enterprise RAG projects on one FastAPI platform.
- Demo mode + landing UI, eval harness (Recall@3 1.0, MRR 0.875, golden 12/12).
- Docker/compose, CI, threat model, runbook, ADRs, VPS CD artifacts.

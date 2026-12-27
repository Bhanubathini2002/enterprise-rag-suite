# Per-project notes: architecture, data model, failure modes, metrics/SLOs

Shared SLOs unless noted: p95 ask latency < 2s (single-retrieval routes),
citation coverage 100% on non-abstained answers, ACL leakage = 0 (tested),
abstention is a success state, never an error.

## 1. Semantic RAG — HR policy & benefits (`semantic-hr`)
- Architecture: concept-aware embeddings → cosine search → extractive cited answer.
- Data: handbook/benefits chunks with `departments` ACL (comp bands = HR-only).
- Failure modes: synonym drift; stale policy versions → version metadata + effective-date filter.
- Metrics: Recall@3 on paraphrase golden set, ACL-denied rate, abstention rate.

## 2. Hybrid RAG — Legal clause search (`hybrid-legal`)
- Architecture: BM25 ∥ vector → RRF fusion → lexical reranker (cross-encoder in prod).
- Data: clauses with jurisdiction/effective/type metadata; playbook distractors in seed.
- Failure modes: defined-term ambiguity, superseded clauses → effective-date filters, clause-id exact-match boost.
- Metrics: exact-clause MRR (must be 1.0), filter correctness, Recall@5.

## 3. Graph RAG — AML/fraud (`graph-aml`)
- Architecture: typed graph store, BFS multi-hop traversal, path-evidence answers.
- Data: customer/account/device/transaction/merchant nodes; owns/uses_device/sent/to_merchant edges.
- Failure modes: entity-resolution errors, graph explosion → hop budget, risk-ranked path pruning.
- Metrics: path precision (analyst-reviewed), ring-detection recall, hops-to-evidence.

## 4. Hierarchical RAG — Filings/manuals (`hierarchical-filings`)
- Architecture: section-summary index routes first; chunk search inside routed sections; parent/sibling expansion.
- Data: document → section (summary) → chunk, `section_key` metadata linking levels.
- Failure modes: mis-routing on cross-section questions → top-2 sections, fallback to flat search on low scores.
- Metrics: routing accuracy, Recall@3 within routed sections, expansion usefulness.

## 5. Multimodal RAG — Claims evidence (`multimodal-claims`)
- Architecture: per-modality assets (text/table/image/diagram) in one index; vision/OCR provider interfaces.
- Data: claim id, page, region (bbox / table row), modality on every citation.
- Failure modes: OCR/caption errors → confidence per asset, human review queue; never fabricate OCR.
- Metrics: region-citation accuracy, modality mix per answer, adjuster acceptance rate.

## 6. Agentic RAG — Service desk (`agentic-servicedesk`)
- Architecture: planner → tool registry (ticket/CMDB/runbook) → verification → escalation; step budget.
- Data: tickets, CMDB CIs, runbook corpus; full step trace per answer.
- Failure modes: tool errors, loops → budget + verification gate + human escalation; read-only tools by default.
- Metrics: verified-resolution rate, escalation rate, steps/answer, tool error rate.

## 7. Corrective RAG — Regulated support (`corrective-support`)
- Architecture: grader (Correct/Ambiguous/Incorrect) → query rewrite → approved fallback → abstain.
- Data: primary support KB + approved regulator/manufacturer bulletins as fallback.
- Failure modes: grader miscalibration → threshold tuning on labelled set; fallback staleness → bulletin versioning.
- Metrics: grade distribution, fallback rescue rate, abstention precision (regulated: prefer abstain).

## 8. Self-RAG — Clinical protocol (`selfrag-clinical`)
- Architecture: retrieve-or-not gate → reflection loop (relevance/support/utility) → revise once → cite-or-abstain.
- Data: protocol sections (dosing/eligibility/safety). Inference-time critic, not a fine-tune.
- Failure modes: critic gaming by extractive answers → support measured vs evidence tokens; utility requires specifics.
- Metrics: reflection-score distribution, abstention rate, citation support ≥ 0.6 gate.

## 9. Adaptive RAG — Employee router (`adaptive-router`)
- Architecture: complexity classifier → direct / single / multi-hop under cost-latency-quality policy; rationale log.
- Data: route log with features, rationale, est. cost/latency per decision.
- Failure modes: under-routing hard questions → quality feedback loop; over-routing → cost alerts.
- Metrics: route mix, cost/answer, quality by route, rationale auditability.

## 10. RAFT — Underwriting adaptation (`raft-underwriting`)
- Architecture: dataset builder (oracle p=0.8 + shuffled distractors, cited-CoT) → LoRA SFT (GPU host) → eval vs base RAG.
- Data: underwriting QA pairs, distractor pool, train/val split; `configs/raft_lora.json`.
- Failure modes: distractor leakage, position bias (shuffled), memorisation without oracle → abstain examples included.
- Metrics: citation rate, token overlap vs gold, abstention correctness; gate: beat base RAG before serving.
- Status: **not trained** in this repo (no GPU/keys); serving = base RAG, labelled in trace.

## SLOs & error budgets (all projects)
- Availability 99.9% monthly (demo: best-effort); p95 latency <2s single-route, <8s multi-hop.
- Citation coverage 100% on non-abstained answers; ACL leakage budget = 0.
- Abstention budget: alert if abstention rate moves >10pts week-over-week (corpus/grader drift).
- Error budget burn: 2% failed asks/month halts feature merges until reliability work lands.

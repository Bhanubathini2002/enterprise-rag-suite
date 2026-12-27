# Eval report (generated 2026-12-27 from actual runs)

Deterministic local providers, synthetic seed data. These numbers measure
retrieval/routing/harness correctness, not a production LLM.

## Retrieval
- Mean Recall@3: **1.0**  ·  Mean MRR: **0.875**

| Project | Query | Recall@3 | MRR | Top hit |
|---|---|---|---|---|
| semantic-hr | how much time off do I get each year | 1.0 | 1.0 | hr-leave |
| semantic-hr | what healthcare coverage does the company pay for | 1.0 | 0.5 | hr-comp |
| hybrid-legal | Clause 9.4.2 indemnification cap | 1.0 | 1.0 | lg-9-4-2 |
| hybrid-legal | confidential information definition three years | 1.0 | 1.0 | lg-3-1 |
| hierarchical-filings | how much did revenue grow | 1.0 | 1.0 | hf-fin-1 |
| hierarchical-filings | cybersecurity risk exposure | 1.0 | 0.5 | hf-risk-1 |
| multimodal-claims | photo of warped flooring water stain kitchen | 1.0 | 1.0 | mm-img-1 |
| multimodal-claims | repair estimate flooring replacement cost | 1.0 | 1.0 | mm-table-1 |

## Golden answers
- Passed: **12/12**

| Project | Query | Passed | Abstained | Citations |
|---|---|---|---|---|
| semantic-hr | how many vacation days do employees accrue | True | False | 3 |
| hybrid-legal | Clause 9.4.2 indemnification cap | True | False | 3 |
| graph-aml | investigate Alice for fraud links | True | False | 1 |
| hierarchical-filings | what was revenue growth and margin | True | False | 3 |
| multimodal-claims | what damage does the kitchen photo show | True | False | 3 |
| agentic-servicedesk | resolve INC-501 VPN login fails | True | False | 2 |
| corrective-support | how do refunds work | True | False | 2 |
| corrective-support | what is the weather on Mars tomorrow | True | True | 0 |
| selfrag-clinical | what dose of medication in protocol XYZ | True | False | 2 |
| selfrag-clinical | hello | True | False | 0 |
| adaptive-router | how many leave days in the policy | True | False | 3 |
| raft-underwriting | smoker loading tobacco underwriting | True | False | 2 |

## RAFT harness (no trained model)
- {"n": 6, "mean_token_overlap": 1.0, "citation_rate": 0.833, "reasoning_rate": 1.0, "trained_model_evaluated": false}
- `trained_model_evaluated: false` — harness sanity check on gold-format outputs only.

## Real-data eval (2026-12-27, fetched samples, separate from synthetic above)

Deterministic hashing embedder on real text — these measure the local fake,
not a production embedding model/LLM. Full provenance: docs/DATASETS.md.
Fetched to local cache only; no rows committed.

| Dataset | Records | Chunks indexed | Queries | Recall@3 | MRR | Notes |
|---|---:|---:|---:|---:|---:|---|
| OPM HR (semantic-hr corpus) | 8 pages | 124 | — | — | — | Corpus-only, public domain |
| BEIR SciFact (benchmark) | 300 | 5,183 corpus | 300 | 0.1908 | 0.1596 | qrels test labels |
| CUAD (hybrid-legal) | 146 QA / 20 contracts | 888 | 146 | 0.0616 | 0.0403 | BM25+vector+RRF; questions are generic clause-category templates, hard across contracts |
| FinanceBench sample | 100 | 125 evidence | 100 | 0.17 | 0.1941 | CC BY-NC, eval-only |
| ChartQA sample | 100 | 100 | 100 | 0.03 | 0.0293 | Images not redistributed; text-only chunk, retrieval not meaningful until vision provider |
| Support tickets | 100 | 100 | 100 | 1.0 | 0.9783 | Query includes ticket body excerpt — self-match, inflated; CC BY-NC |
| MultiWOZ 2.2 | 100 | 100 | 100 | 0.12 | 0.1038 | First user turn vs system turns |
| PubMedQA labeled | 100 | 330 | 100 | 0.3999 | 0.7379 | Labels yes 58 / no 26 / maybe 16; research QA only |

Derived: adaptive tiers over 946 real queries — single-retrieval 682,
multi-hop 241, direct 23 (heuristic labels). RAFT oracle/distractor examples
derived from CUAD+FinanceBench records: 246 (no model trained).
Not fetched: IBM AML (Kaggle; smallest file 476 MB, user decision pending),
EDGAR filing (needs SEC contact User-Agent; script ready). Synthetic golden
above remains 12/12 — never blend the two.

### Elliptic graph — local-only aggregate eval (CC BY-NC-ND 4.0)

Downloaded by the user under their own Kaggle account 2026-12-27 into the
local cache; data is never committed or served publicly, and only aggregate
counts/metrics are reported here (no node ids or rows). Verified actuals match
the registry expectation exactly: **203,769 nodes / 234,355 edges**; labels
illicit 4,545 · licit 42,019 · unknown 157,205. Load 0.56s, peak RSS ~185 MB.
Undirected graph: 49 components (largest 7,880), mean degree 2.30, max 473,
no isolated nodes. Over 500 illicit seeds: mean 1-hop neighborhood 1.9,
mean 2-hop neighborhood 24.1, mean labeled-illicit precision within 2 hops
0.605, illicit recall within 2 hops of seeds 0.117. Illicit-neighbor ranking
(in-sample homophily diagnostic, not a classifier; illicit base rate among
labeled nodes 0.098): average precision 0.232, precision@100 0.14,
precision@1000 0.579, recall@1000 0.127. Reproduce locally with
`python scripts/eval_elliptic_local.py` after placing the Kaggle CSVs in the
dataset cache.

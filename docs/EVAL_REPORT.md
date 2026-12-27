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

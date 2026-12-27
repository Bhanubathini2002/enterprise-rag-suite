"""Eval harness: Recall@k / MRR for retrieval projects + golden cases with
faithfulness (citation presence) checks. Runs fully offline."""

from __future__ import annotations

from . import build_registry
from .core import Principal


def recall_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float:
    return len(set(ranked_ids[:k]) & relevant) / max(1, len(relevant))


def mrr(ranked_ids: list[str], relevant: set[str]) -> float:
    for i, rid in enumerate(ranked_ids, 1):
        if rid in relevant:
            return 1.0 / i
    return 0.0


# (project, query, expected chunk ids) — retrieval golden set
RETRIEVAL_GOLDEN = [
    ("semantic-hr", "how much time off do I get each year", {"hr-leave"}),
    ("semantic-hr", "what healthcare coverage does the company pay for", {"hr-benefits"}),
    ("hybrid-legal", "Clause 9.4.2 indemnification cap", {"lg-9-4-2"}),
    ("hybrid-legal", "confidential information definition three years", {"lg-3-1"}),
    ("hierarchical-filings", "how much did revenue grow", {"hf-fin-1"}),
    ("hierarchical-filings", "cybersecurity risk exposure", {"hf-risk-2"}),
    ("multimodal-claims", "photo of warped flooring water stain kitchen", {"mm-img-1"}),
    ("multimodal-claims", "repair estimate flooring replacement cost", {"mm-table-1"}),
]


def _ranked(project, query: str, p: Principal) -> list[str]:
    if hasattr(project, "search"):  # hybrid
        return [h.chunk.id for h in project.search(query, p, k=5)]
    if hasattr(project, "chunk_store"):  # hierarchical: routed sections first
        routed = project.route(query, p)
        return [
            h.chunk.id
            for h in project.chunk_store.search(query, p, k=8)
            if h.chunk.metadata["section_key"] in routed
        ]
    return [h.chunk.id for h in project.store.search(query, p, k=5)]


def run_retrieval_eval(registry=None, principal: Principal | None = None) -> dict:
    registry = registry or build_registry()
    p = principal or Principal(departments=("all-staff", "hr"))
    rows = []
    for name, query, relevant in RETRIEVAL_GOLDEN:
        ranked = _ranked(registry[name], query, p)
        rows.append(
            {
                "project": name,
                "query": query,
                "ranked": ranked,
                "recall@3": recall_at_k(ranked, relevant, 3),
                "mrr": round(mrr(ranked, relevant), 3),
            }
        )
    n = max(1, len(rows))
    return {
        "cases": rows,
        "mean_recall@3": round(sum(r["recall@3"] for r in rows) / n, 3),
        "mean_mrr": round(sum(r["mrr"] for r in rows) / n, 3),
    }


# (project, query, must_contain_citation, expect_abstain)
GOLDEN_ANSWERS = [
    ("semantic-hr", "how many vacation days do employees accrue", True, False),
    ("hybrid-legal", "Clause 9.4.2 indemnification cap", True, False),
    ("graph-aml", "investigate Alice for fraud links", True, False),
    ("hierarchical-filings", "what was revenue growth and margin", True, False),
    ("multimodal-claims", "what damage does the kitchen photo show", True, False),
    ("agentic-servicedesk", "resolve INC-501 VPN login fails", True, False),
    ("corrective-support", "how do refunds work", True, False),
    ("corrective-support", "what is the weather on Mars tomorrow", False, True),
    ("selfrag-clinical", "what dose of medication in protocol XYZ", True, False),
    ("selfrag-clinical", "hello", False, False),
    ("adaptive-router", "how many leave days in the policy", True, False),
    ("raft-underwriting", "smoker loading tobacco underwriting", True, False),
]


def run_golden_eval(registry=None, principal: Principal | None = None) -> dict:
    registry = registry or build_registry()
    p = principal or Principal(departments=("all-staff", "hr"))
    rows = []
    for name, query, need_cite, expect_abstain in GOLDEN_ANSWERS:
        ans = registry[name].ask(query, p)
        ok = (ans.abstained == expect_abstain) and (bool(ans.citations) if need_cite else True)
        rows.append(
            {
                "project": name,
                "query": query,
                "passed": ok,
                "abstained": ans.abstained,
                "citations": len(ans.citations),
            }
        )
    return {"cases": rows, "passed": sum(r["passed"] for r in rows), "total": len(rows)}

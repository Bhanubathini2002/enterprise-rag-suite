"""Offline demo / eval CLI: `python -m ragsuite.__main__ [--eval]`"""

import json
import sys

from . import PROJECT_META, build_registry
from .core import Principal
from .evalharness import run_golden_eval, run_retrieval_eval

DEMO = {
    "semantic-hr": "how much time off can I take each year",
    "hybrid-legal": "Clause 9.4.2 indemnification cap",
    "graph-aml": "investigate Alice for fraud links",
    "hierarchical-filings": "how much did revenue grow and what is gross margin",
    "multimodal-claims": "what damage does the kitchen photo show",
    "agentic-servicedesk": "resolve INC-501 VPN login fails",
    "corrective-support": "can I cancel my regulated credit agreement in the cooling-off period",
    "selfrag-clinical": "what dose of study medication do participants receive",
    "adaptive-router": "investigate and resolve INC-501 and compare with INC-502",
    "raft-underwriting": "smoker loading tobacco underwriting",
}


def main():
    registry = build_registry()
    if "--eval" in sys.argv:
        print(
            json.dumps(
                {"retrieval": run_retrieval_eval(registry), "golden": run_golden_eval(registry)}, indent=2
            )
        )
        return
    p = Principal(departments=("all-staff", "hr"))
    for pid, technique, use_case in PROJECT_META:
        ans = registry[pid].ask(DEMO[pid], p)
        print(f"\n=== {technique} — {use_case} [{pid}]")
        print(f"Q: {DEMO[pid]}\nA: {ans.answer}")
        print(f"citations={len(ans.citations)} abstained={ans.abstained} confidence={ans.confidence}")


if __name__ == "__main__":
    main()

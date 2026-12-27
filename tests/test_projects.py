"""Distinctive-mechanism tests: one (or more) per project, proving the
technique that makes it different from the other nine."""

from ragsuite import build_registry
from ragsuite.core import Principal

R = build_registry()
STAFF = Principal(departments=("all-staff",))
HR = Principal(departments=("all-staff", "hr"))


# 1 Semantic: paraphrase with no shared keywords still finds the policy; ACL hides comp bands
def test_semantic_paraphrase_and_acl():
    ans = R["semantic-hr"].ask("how much time off can I take each year", STAFF)
    assert not ans.abstained and ans.citations[0]["chunk_id"] == "hr-leave"
    hidden = R["semantic-hr"].ask("what are the compensation salary bands and bonus", STAFF)
    assert all(c["chunk_id"] != "hr-comp" for c in hidden.citations)
    shown = R["semantic-hr"].ask("what are the compensation salary bands and bonus", HR)
    assert shown.citations[0]["chunk_id"] == "hr-comp"


# 2 Hybrid: exact clause number beats semantic-only; metadata filters work
def test_hybrid_exact_clause_beats_semantic():
    proj = R["hybrid-legal"]
    q = "Clause 9.4.2 indemnification cap"
    hybrid = proj.search(q, STAFF, k=3, mode="hybrid")
    semantic = proj.search(q, STAFF, k=3, mode="semantic")
    assert hybrid[0].chunk.id == "lg-9-4-2"
    assert semantic[0].chunk.id != "lg-9-4-2" or hybrid[0].score > semantic[0].score
    eu = proj.ask("confidentiality sub-processors GDPR", STAFF, filters={"jurisdiction": "EU"})
    assert eu.citations and eu.citations[0]["chunk_id"] == "lg-5-2"
    recent = proj.search("indemnification", STAFF, filters={"effective_gte": "2025-01-01"})
    assert all(h.chunk.metadata["effective"] >= "2025-01-01" for h in recent)


# 3 Graph: multi-hop path evidence + shared-device ring detection
def test_graph_multihop_path_and_shared_device():
    proj = R["graph-aml"]
    assert proj.shared_device_customers("cust:alice") == ["cust:carol"]
    ans = proj.ask("investigate Alice for fraud links", STAFF)
    assert "cust:carol" in ans.answer and "Path evidence" in ans.answer
    assert any("merch:M7" in c["title"] for c in ans.citations)
    paths = proj.paths("cust:alice", max_hops=4, target_kind="merchant")
    assert any(len(p) >= 3 for p in paths)  # customer->account->txn->merchant


# 4 Hierarchical: summary routing + parent-context expansion
def test_hierarchical_routing_and_expansion():
    proj = R["hierarchical-filings"]
    routed = proj.route("revenue sales growth profit", STAFF)
    assert routed[0].endswith("Financial Results")
    ans = proj.ask("how much did revenue grow and what is gross margin", STAFF)
    assert ans.citations[0]["chunk_id"] == "hf-fin-1"
    assert ans.trace["parent_context"]["section"] == "Financial Results"
    assert ans.trace["parent_context"]["siblings"]  # expansion actually happened


# 5 Multimodal: image/table retrieval with page+region citations
def test_multimodal_regions_and_modalities():
    proj = R["multimodal-claims"]
    img = proj.ask("photo showing warped flooring and water stain under sink", STAFF)
    assert img.citations[0]["chunk_id"] == "mm-img-1"
    assert img.citations[0]["page"] == 3 and img.citations[0]["region"].startswith("bbox:")
    tbl = proj.ask(
        "repair estimate table flooring replacement total cost", STAFF, filters={"claim": "CLM-1042"}
    )
    assert tbl.citations[0]["modality"] == "table"


# 6 Agentic: planner + tools + verification; escalation when unverifiable
def test_agentic_plan_tools_verify_escalate():
    proj = R["agentic-servicedesk"]
    ans = proj.ask("resolve INC-501 VPN login fails", STAFF)
    steps = [s["step"] for s in ans.trace["steps"]]
    assert steps == ["ticket_lookup", "cmdb_lookup", "runbook_search", "verify"]
    assert not ans.trace["escalated"] and "network-team" in ans.answer and ans.citations
    esc = proj.ask("resolve INC-999 unknown quantum flux issue", STAFF)
    assert esc.trace["escalated"] or esc.abstained


# 7 CRAG: grading, rewrite, fallback, abstain
def test_crag_grades_fallback_abstain():
    proj = R["corrective-support"]
    ok = proj.ask("how do refunds work", STAFF)
    assert ok.trace["attempts"][0]["grade"] == "Correct" and not ok.abstained
    fb = proj.ask("can I cancel my regulated credit agreement in the cooling-off period", STAFF)
    assert not fb.abstained and "fallback" in fb.answer
    no = proj.ask("what is the weather on Mars tomorrow", STAFF)
    assert no.abstained and len(no.trace["attempts"]) == 3


# 8 Self-RAG: retrieve-or-not, reflection loop, cite-or-abstain
def test_selfrag_reflection_loop():
    proj = R["selfrag-clinical"]
    chat = proj.ask("hello", STAFF)
    assert chat.trace["retrieve"] is False and not chat.citations
    ans = proj.ask("what dose of study medication do participants receive", STAFF)
    assert not ans.abstained and ans.citations
    refl = ans.trace["rounds"][-1]["reflection"]
    assert refl["support"] >= 0.6 and set(refl) == {"relevance", "support", "utility"}
    no = proj.ask("what is the stock price of the sponsor company", STAFF)
    assert no.abstained


# 9 Adaptive: three routing tiers with logged rationale + policy costs
def test_adaptive_routing_tiers():
    proj = R["adaptive-router"]
    assert proj.classify("hello")[0] == "direct"
    assert proj.classify("how many leave days does the policy give")[0] == "single"
    assert proj.classify("investigate and resolve INC-501 and compare with INC-502")[0] == "multi_hop"
    ans = proj.ask("how many leave days does the policy give", STAFF)
    assert ans.trace["route"] == "single" and ans.trace["rationale"]
    assert ans.trace["est_cost_usd"] < proj.POLICY["multi_hop"]["est_cost_usd"]
    assert proj.route_log  # rationale logged


# 10 RAFT: oracle+distractor formatting, abstain examples, split, honest eval
def test_raft_dataset_and_eval_harness():
    proj = R["raft-underwriting"]
    data = proj.build_dataset(seed=42)
    assert len(data) == len(proj.QA)
    for ex in data:
        assert "##Reasoning:" in ex["output"] and "##Answer:" in ex["output"]
        assert "[doc" in ex["input"]
        if ex["has_oracle"]:
            assert "[doc" in ex["output"].split("##Answer:")[-1]  # cited answer
    train, val = proj.split(data)
    assert train and val and len(train) + len(val) == len(data)
    cfg = proj.lora_config()
    assert cfg["method"].startswith("LoRA") and "not run" in cfg["note"]
    report = proj.eval_vs_base([e["output"] for e in data])
    assert report["citation_rate"] > 0 and report["trained_model_evaluated"] is False
    ans = proj.ask("smoker loading tobacco underwriting", STAFF)
    assert "not trained" in ans.trace["serving"]

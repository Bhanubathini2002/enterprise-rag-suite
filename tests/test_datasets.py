"""Offline loader/registry tests with synthetic-shaped fixtures.

No real dataset rows are committed (licenses vary; see docs/DATASETS.md).
Fixtures mimic each source's schema with invented content.
"""

import csv

from ragsuite.datasets import (
    REGISTRY,
    classify_complexity,
    derive_adaptive,
    derive_raft,
    elliptic_adjacency,
    elliptic_local_eval,
    k_hop_neighborhood,
    load_chartqa,
    load_cuad,
    load_edgar_filing,
    load_elliptic_local,
    load_financebench,
    load_ibm_aml_local,
    load_multiwoz,
    load_pubmedqa,
    load_scifact,
    load_support_tickets,
    parse_qrels_tsv,
    records_from_jsonl,
    records_to_jsonl,
    sources_for_project,
)

PROJECTS = {
    "semantic-hr", "hybrid-legal", "graph-aml", "hierarchical-filings", "multimodal-claims",
    "agentic-servicedesk", "corrective-support", "selfrag-clinical", "adaptive-router", "raft-underwriting",
}


def test_registry_covers_all_projects_with_provenance():
    assert {s.project for s in REGISTRY.values()} == PROJECTS
    for s in REGISTRY.values():
        assert s.license and s.attribution and s.accessed
        if s.login_required:
            assert s.login_detail  # exact login needed, never credentials in code


def test_login_gated_sources_are_graph_only():
    gated = {s.id for s in REGISTRY.values() if s.login_required}
    assert gated == {"elliptic", "ibm-aml"}
    assert all("Kaggle" in REGISTRY[g].login_detail for g in gated)


def test_scifact_loader_and_qrels():
    corpus = [{"_id": "1", "title": "T", "text": "alpha evidence"}, {"_id": "2", "title": "", "text": "beta"}]
    queries = [{"_id": "9", "title": "", "text": "alpha claim"}]
    qrels = parse_qrels_tsv("query-id\tcorpus-id\tscore\n9\t1\t1\n9\t2\t0\n")
    recs = load_scifact(corpus, queries, qrels)
    assert recs[0].relevant_chunk_ids == ["scifact-1"]
    assert recs[0].chunks[0].metadata["source"] == "scifact"


def test_cuad_span_maps_to_relevant_chunk_and_redacts_pii():
    context = "x" * 1500 + " indemnity cap applies. Contact a@b.com or 555-123-4567."
    data = {"data": [{"title": "MSA", "paragraphs": [{"context": context, "qas": [
        {"id": "q1", "question": "indemnity cap?", "answers": [{"text": "indemnity cap applies", "answer_start": 1501}]}
    ]}]}]}
    recs = load_cuad(data)
    assert recs and recs[0].relevant_chunk_ids
    joined = " ".join(c.text for c in recs[0].chunks)
    assert "a@b.com" not in joined and "555-123-4567" not in joined


def test_financebench_pubmedqa_chartqa_loaders():
    fb = load_financebench([{"financebench_id": "f1", "company": "Acme", "doc_name": "Acme_2020_10K",
                              "question": "revenue?", "answer": "$1", "evidence": [{"evidence_text": "revenue $1", "evidence_page_num": 3}],
                              "doc_type": "10k", "doc_period": "2020", "question_type": "metrics"}])
    assert fb[0].chunks[0].page == 3 and fb[0].metadata["noncommercial"]
    pq = load_pubmedqa([{"pubid": 1, "question": "does x help?", "context": {"contexts": ["trial text"]},
                         "long_answer": "yes it helps", "final_decision": "yes"}])
    assert pq[0].label == "yes" and "not clinical advice" in pq[0].metadata["disclaimer"]
    cq = load_chartqa([{"query": "highest bar?", "label": ["Blue"], "human_or_machine": "human"}])
    assert cq[0].answer == "Blue" and cq[0].chunks[0].modality == "image"
    assert cq[0].chunks[0].metadata["image_redistributed"] is False


def test_tickets_and_multiwoz_loaders():
    tk = load_support_tickets([
        {"subject": "VPN down", "body": "cannot login", "answer": "reset gateway", "type": "Incident",
         "queue": "Technical Support", "priority": "high", "language": "en"},
        {"subject": "x", "body": "y", "answer": "z", "type": "Incident", "queue": "q", "priority": "low", "language": "de"},
    ])
    assert len(tk) == 1 and tk[0].label == "Incident"
    mw = load_multiwoz([{"dialogue_id": "d1", "services": ["hotel"], "turns": [
        {"speaker": "USER", "utterance": "need a hotel"}, {"speaker": "SYSTEM", "utterance": "booked"}]}])
    assert mw[0].query == "need a hotel" and mw[0].answer == "booked"


def test_edgar_section_split():
    text = "<html>intro " + "a " * 200 + "ITEM 1A. RISK FACTORS " + "risk text " * 100 + \
           "ITEM 7. MANAGEMENT DISCUSSION " + "revenue grew " * 100 + "</html>"
    recs = load_edgar_filing(text, company="Acme", accession="0001")
    sections = {c.section for c in recs[0].chunks}
    assert any("RISK" in s for s in sections)


def test_graph_local_loaders(tmp_path):
    classes, edges = tmp_path / "c.csv", tmp_path / "e.csv"
    with open(classes, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["txId", "class"])
        w.writerow([1, "1"])
        w.writerow([2, "2"])
    with open(edges, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["txId1", "txId2"])
        w.writerow([1, 2])
    g = load_elliptic_local(classes, edges)
    assert g["edges"] == [("1", "2")] and "NC-ND" in g["license"]
    aml = tmp_path / "aml.csv"
    with open(aml, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Account", "Account.1", "Is Laundering"])
        w.writerow(["A", "B", 1])
    g2 = load_ibm_aml_local(aml)
    assert g2["edges"] == [("A", "B")] and g2["labels"] == {"0": "1"}


def test_derived_adaptive_and_raft_and_jsonl_roundtrip():
    recs = load_financebench([
        {"financebench_id": f"f{i}", "company": "C", "doc_name": "D", "question": f"revenue {i}?",
         "answer": f"${i}", "evidence": [{"evidence_text": f"revenue ${i}"}], "doc_type": "10k",
         "doc_period": "2020", "question_type": "m"} for i in range(6)
    ])
    assert classify_complexity("hello") == "direct"
    assert classify_complexity("compare revenue and margins across segments and explain why") == "multi-hop"
    assert derive_adaptive(recs)
    raft = derive_raft(recs, n_distractors=3)
    assert raft and sum(d["oracle"] for d in raft[0]["documents"]) == 1
    assert raft[0]["citation"]
    back = records_from_jsonl(records_to_jsonl(recs))
    assert back[0].id == recs[0].id and back[0].chunks[0].text == recs[0].chunks[0].text


def test_sources_for_project():
    assert {s.id for s in sources_for_project("graph-aml")} == {"elliptic", "ibm-aml"}


def test_elliptic_local_eval_aggregate_only_synthetic():
    # Invented tiny graph: illicit cluster a-b-c, licit d, unknown e, isolated f.
    graph = {
        "source": "elliptic",
        "license": "CC BY-NC-ND 4.0",
        "nodes": {"tx-alpha": "1", "tx-beta": "1", "tx-gamma": "1",
                  "tx-delta": "2", "tx-epsilon": "unknown", "tx-zeta": "2"},
        "edges": [("tx-alpha", "tx-beta"), ("tx-beta", "tx-gamma"),
                  ("tx-gamma", "tx-delta"), ("tx-delta", "tx-epsilon")],
    }
    adj = elliptic_adjacency(graph["edges"])
    assert k_hop_neighborhood(adj, "tx-alpha", 2) == {"tx-beta", "tx-gamma"}
    r = elliptic_local_eval(graph)
    assert r["local_only"] is True and r["nodes"] == 6 and r["edges"] == 4
    assert r["label_distribution"] == {"illicit": 3, "licit": 2, "unknown": 1}
    assert r["isolated_nodes"] == 1 and r["components"] == 2
    assert r["illicit_recall_within_2hop_of_seeds"] == 1.0
    # Aggregate-only: no node ids anywhere in the result.
    assert not any(node in str(r) for node in graph["nodes"])

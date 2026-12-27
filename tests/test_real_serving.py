"""Real-data serving: license gate, mocked fetch, fallback, badge truth."""

from fastapi.testclient import TestClient

from ragsuite import build_registry
from ragsuite.api import create_app
from ragsuite.core import Principal
from ragsuite.datasets import RealRecord, load_cuad, load_multiwoz, load_opm_page, load_pubmedqa
from ragsuite.serving import FETCHERS, POLICIES, RealDataServing, source_allowed_publicly
from ragsuite.ui import dataset_info, sample_questions

P = Principal(departments=("all-staff", "hr"))


def fake_fetchers():
    return {
        "opm-hr": lambda cache: [
            load_opm_page(
                "Paid parental leave",
                "https://example.invalid/opm",
                "<html><body>Federal employees may take 12 weeks of paid parental leave "
                "after a birth or placement. " * 8 + "</body></html>",
            )
        ],
        "cuad": lambda cache: load_cuad(
            {
                "data": [
                    {
                        "title": "Fixture Agreement",
                        "paragraphs": [
                            {
                                "context": "Governing Law. This Agreement shall be governed by the laws of Delaware. "
                                "Either party may terminate for convenience with ninety days notice. " * 4,
                                "qas": [
                                    {
                                        "id": "q1",
                                        "question": "governing law",
                                        "answers": [{"text": "laws of Delaware", "answer_start": 30}],
                                    }
                                ],
                            }
                        ],
                    }
                ]
            }
        ),
        "multiwoz": lambda cache: load_multiwoz(
            [
                {
                    "dialogue_id": "fix1",
                    "services": ["restaurant"],
                    "turns": [
                        {"speaker": "USER", "utterance": "I need a chinese restaurant in the centre"},
                        {"speaker": "SYSTEM", "utterance": "Golden Wok serves chinese food in the centre."},
                    ],
                }
            ]
        ),
        "pubmedqa": lambda cache: load_pubmedqa(
            [
                {
                    "pubid": 1,
                    "question": "Do mitochondria play a role in programmed cell death?",
                    "context": {"contexts": ["Mitochondria play a central role in programmed cell death."]},
                    "long_answer": "Yes.",
                    "final_decision": "yes",
                }
            ]
        ),
    }


def test_license_gate_table():
    public = {p.project for p in POLICIES.values() if p.public}
    assert public == {"semantic-hr", "hybrid-legal", "corrective-support", "selfrag-clinical"}
    # NC/GPL/NC-ND sources: no public serving, no fetcher code path.
    for src in ("financebench", "support-tickets", "elliptic", "chartqa", "scifact", "ibm-aml", "edgar"):
        assert not source_allowed_publicly(src), src
        assert src not in FETCHERS, src
    for src in ("opm-hr", "cuad", "multiwoz", "pubmedqa"):
        assert source_allowed_publicly(src) and src in FETCHERS
    # Synthetic-only projects have no source at all.
    assert POLICIES["adaptive-router"].source_id is None
    assert POLICIES["raft-underwriting"].source_id is None
    assert "not clinical advice" in POLICIES["selfrag-clinical"].disclaimer


def test_mocked_fetch_serves_real_with_citations(tmp_path):
    reg = build_registry()
    serving = RealDataServing(reg, cache_dir=tmp_path, enabled=True, fetchers=fake_fetchers())
    for pid in ("semantic-hr", "hybrid-legal", "corrective-support", "selfrag-clinical"):
        st = serving.load_project(pid)
        assert st.state == "real" and st.chunks >= 1, (pid, st.detail)
    ans = reg["semantic-hr"].ask("how much paid parental leave after a birth", P)
    assert not ans.abstained and ans.citations
    assert ans.citations[0]["source"] == "opm-hr"
    assert "public domain" in ans.citations[0]["license"]
    ans = reg["hybrid-legal"].ask("what does the contract say about governing law", P)
    assert not ans.abstained and ans.citations[0]["attribution"].startswith("The Atticus Project")
    # Off-topic abstains on real corpus (lexical gate), incl. CRAG.
    assert reg["hybrid-legal"].ask("what is the weather on Mars today", P).abstained
    assert reg["corrective-support"].ask("what is the weather on Mars today", P).abstained
    # Cache + manifest written outside git with hash.
    assert (tmp_path / "manifest.json").exists() and (tmp_path / "opm-hr.jsonl").exists()


def test_cache_hash_verification_and_refetch(tmp_path):
    reg = build_registry()
    serving = RealDataServing(reg, cache_dir=tmp_path, enabled=True, fetchers=fake_fetchers())
    assert serving.load_project("semantic-hr").state == "real"
    # Tamper: hash mismatch must not serve tampered cache; refetch restores.
    (tmp_path / "opm-hr.jsonl").write_text('{"id":"x"}\n')
    reg2 = build_registry()
    serving2 = RealDataServing(reg2, cache_dir=tmp_path, enabled=True, fetchers=fake_fetchers())
    assert serving2.load_project("semantic-hr").state == "real"
    assert not reg2["semantic-hr"].ask("paid parental leave birth", P).abstained


def test_fetch_failure_falls_back_to_synthetic(tmp_path):
    def boom(cache):
        raise RuntimeError("network down")

    reg = build_registry()
    serving = RealDataServing(reg, cache_dir=tmp_path, enabled=True, fetchers={"opm-hr": boom})
    st = serving.load_project("semantic-hr")
    assert st.state == "fallback" and "synthetic" in st.detail
    ans = reg["semantic-hr"].ask("how much time off can I take each year", P)
    assert not ans.abstained and "20 days" in ans.answer  # synthetic seed intact


def test_nc_project_never_loads_without_local_flag(tmp_path):
    reg = build_registry()
    serving = RealDataServing(reg, cache_dir=tmp_path, enabled=True, fetchers=fake_fetchers())
    for pid in ("graph-aml", "hierarchical-filings", "multimodal-claims", "agentic-servicedesk"):
        st = serving.load_project(pid)
        assert st.state == "synthetic", pid
        assert not serving.eligible(pid)


def test_badge_and_questions_follow_actual_state(tmp_path):
    reg = build_registry()
    serving = RealDataServing(reg, cache_dir=tmp_path, enabled=True, fetchers=fake_fetchers())
    before = dataset_info("semantic-hr", serving.states["semantic-hr"].to_dict())
    assert before["kind"] == "synthetic" and "synthetic seed" in before["mode"]
    assert "time off" in sample_questions("semantic-hr", serving.states["semantic-hr"].to_dict())[0]
    serving.load_project("semantic-hr")
    after = dataset_info("semantic-hr", serving.states["semantic-hr"].to_dict())
    assert after["kind"] == "real" and after["mode"].startswith("answering from U.S. OPM")
    assert "parental leave" in sample_questions("semantic-hr", serving.states["semantic-hr"].to_dict())[0]
    # NC project badge: synthetic serving, real dataset local/eval-only.
    graph = dataset_info("graph-aml", serving.states["graph-aml"].to_dict())
    assert graph["kind"] == "synthetic" and "local/eval-only" in graph["mode"]


def test_api_ready_and_trace_carry_serving_state(tmp_path):
    app = create_app(
        demo_mode=True, real_data_serving=True,
        serving_fetchers=fake_fetchers(), serving_cache_dir=tmp_path,
    )
    client = TestClient(app)
    app.state.serving._thread.join(timeout=10)
    ready = client.get("/ready").json()
    assert ready["serving"]["semantic-hr"]["state"] == "real"
    assert ready["serving"]["graph-aml"]["state"] == "synthetic"
    meta = client.get("/projects/selfrag-clinical").json()
    assert meta["dataset"]["kind"] == "real"
    assert "not clinical advice" in meta["dataset"]["disclaimer"]
    ans = client.post(
        "/projects/semantic-hr/ask", json={"query": "paid parental leave after a birth"}
    ).json()
    assert ans["trace"]["serving"]["state"] == "real"
    assert ans["citations"] and ans["citations"][0]["source"] == "opm-hr"


def test_disabled_by_default_keeps_synthetic():
    reg = build_registry()
    serving = RealDataServing(reg, enabled=False, fetchers=fake_fetchers())
    assert serving.load_project("semantic-hr").state == "synthetic"
    assert isinstance(RealRecord(id="x", project="p", source="s", query="q"), RealRecord)

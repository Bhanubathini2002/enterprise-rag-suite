from fastapi.testclient import TestClient

from ragsuite.api import create_app
from ragsuite.evalharness import mrr, recall_at_k, run_golden_eval, run_retrieval_eval


def client(**kw):
    return TestClient(create_app(api_key="test-key", **kw), raise_server_exceptions=False)


H = {"x-api-key": "test-key"}


def test_health_projects_and_auth():
    c = client()
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/projects").status_code == 401
    projects = c.get("/projects", headers=H).json()
    assert len(projects) == 10
    r = c.post("/projects/semantic-hr/ask", headers=H, json={"query": "how much vacation time off do I get"})
    assert r.status_code == 200 and r.json()["citations"]
    assert r.headers["x-request-id"]
    assert c.post("/projects/nope/ask", headers=H, json={"query": "x"}).status_code == 404


def test_tenant_acl_via_headers_and_ingest():
    c = client()
    r = c.post(
        "/projects/semantic-hr/ingest",
        headers={**H, "x-tenant-id": "acme"},
        json={
            "source": "wiki",
            "title": "Parental leave",
            "text": "Parental leave is 16 weeks fully paid for new parents.",
            "departments": ["hr"],
        },
    )
    assert r.json()["ingested_chunks"] >= 1
    staff = c.post("/projects/semantic-hr/ask", headers=H, json={"query": "parental leave weeks paid"}).json()
    assert all("Parental" not in cit["title"] for cit in staff["citations"])
    hr = c.post(
        "/projects/semantic-hr/ask",
        headers={**H, "x-departments": "all-staff,hr"},
        json={"query": "parental leave weeks paid"},
    ).json()
    assert any("Parental" in cit["title"] for cit in hr["citations"])


def test_metrics_and_rate_limit():
    c = client(rate_limit=3)
    for _ in range(3):
        assert c.get("/projects", headers=H).status_code == 200
    assert c.get("/projects", headers=H).status_code == 429
    c2 = client()
    c2.get("/projects", headers=H)
    assert "ragsuite_requests_total" in c2.get("/metrics", headers=H).text


def test_eval_harness():
    assert recall_at_k(["a", "b", "c"], {"b"}, 3) == 1.0
    assert mrr(["a", "b"], {"b"}) == 0.5
    retrieval = run_retrieval_eval()
    assert retrieval["mean_recall@3"] >= 0.75, retrieval
    golden = run_golden_eval()
    assert golden["passed"] == golden["total"], golden


def test_demo_mode_public_safe():
    c = TestClient(create_app(demo_mode=True, rate_limit=100), raise_server_exceptions=False)
    home = c.get("/")
    assert home.status_code == 200 and "Enterprise RAG Suite" in home.text
    assert "Demo mode" in home.text and home.headers["x-frame-options"] == "DENY"
    for pid in ("semantic-hr", "hybrid-legal", "graph-aml", "hierarchical-filings",
                "multimodal-claims", "agentic-servicedesk", "corrective-support",
                "selfrag-clinical", "adaptive-router", "raft-underwriting"):
        assert pid in home.text
    r = c.post("/projects/hybrid-legal/ask", json={"query": "Clause 9.4.2 indemnification cap"})
    assert r.status_code == 200 and r.json()["citations"]
    assert c.post("/projects/semantic-hr/ingest",
                  json={"source": "x", "title": "x", "text": "x"}).status_code == 403
    assert c.get("/metrics").status_code == 403
    assert c.get("/openapi.json").status_code == 200

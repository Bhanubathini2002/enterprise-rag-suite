"""Per-project chatbot UI + LLM grounded generation (fake transport only)."""

from fastapi.testclient import TestClient

from ragsuite import PROJECT_META, ui
from ragsuite.api import create_app
from ragsuite.generation import GroundedGenerator, LLMConfig
from ragsuite.ui import INFO_BY_ID, chat_html, dataset_info, landing_html

IDS = [pid for pid, _, _ in PROJECT_META]


def demo_client(**kw):
    return TestClient(create_app(demo_mode=True, rate_limit=1000, **kw), raise_server_exceptions=False)


def test_landing_cards_link_to_chatbots():
    home = landing_html(True)
    for pid in IDS:
        assert f'href="/chat/{pid}"' in home
        assert "Open chatbot" in home


def test_chat_page_for_every_project():
    c = demo_client()
    for pid, technique, _ in PROJECT_META:
        r = c.get(f"/chat/{pid}")
        assert r.status_code == 200, pid
        assert technique.split(" (")[0] in r.text
        assert "answering from" in r.text  # badge mirrors actual serving state
        assert "session" in r.text.lower()  # browser-only history note
        assert "Clear chat" in r.text
    assert c.get("/chat/nope").status_code == 404
    assert chat_html("nope", True) is None


def test_project_metadata_endpoint():
    c = demo_client()
    r = c.get("/projects/semantic-hr")
    assert r.status_code == 200
    body = r.json()
    assert body["chat_url"] == "/chat/semantic-hr"
    assert body["suggested_questions"] and body["dataset"]["name"]
    assert body["llm_generation"] is False  # no env key in tests
    assert c.get("/projects/nope").status_code == 404
    listing = c.get("/projects").json()
    assert all(p["chat_url"] == f"/chat/{p['id']}" for p in listing)


def test_project_intro_on_every_project():
    # Every project explains problem/how/why in one short line each, and the
    # chat page shows them plus clickable starter questions.
    home = landing_html(True)
    assert "About this suite" in home
    assert "recruiters" not in home.lower()
    assert "RAFT is a training pipeline, not a trained model" in home
    for pid in IDS:
        info = INFO_BY_ID[pid]
        for field in ("problem", "how", "why"):
            assert 20 < len(info[field]) < 220, (pid, field)
        page = chat_html(pid, True)
        for label in ("Problem", "How it works", "Why this technique", "Try asking:"):
            assert label in page, (pid, label)
        assert info["problem"] in page and info["how"] in page
        assert 'class="chip"' in page  # clickable starters
    body = demo_client().get("/projects/graph-aml").json()
    assert body["problem"] and body["how"] and body["why"]


def test_dataset_registry_found_via_env_override(tmp_path, monkeypatch):
    # Docker image: package in site-packages, configs/ at /app/configs —
    # registry lookup must not depend on the source-tree layout.
    reg = tmp_path / "datasets.json"
    reg.write_text('{"projects": {"semantic-hr": {"dataset_name": "OPM test",'
                   ' "license": "public domain", "source_url": "https://example.org"}}}')
    monkeypatch.setenv("RAG_DATASETS_REGISTRY", str(reg))
    ui._dataset_registry.cache_clear()
    try:
        info = dataset_info("semantic-hr", {"state": "real", "records": 8, "chunks": 124})
        assert info["kind"] == "real" and "OPM test" in info["mode"]
    finally:
        ui._dataset_registry.cache_clear()


def test_dataset_badge_fallback_is_honest():
    # No serving state supplied = not serving real: badge must say synthetic
    # seed is answering, never imply the public dataset is live.
    info = dataset_info("semantic-hr")
    assert info["kind"] == "synthetic" and "synthetic seed" in info["mode"]
    # NC source: synthetic serving, real dataset local/eval-only.
    fin = dataset_info("hierarchical-filings")
    assert fin["kind"] == "synthetic" and "local/eval-only" in fin["mode"]


def test_chat_ui_is_xss_safe_by_construction():
    page = chat_html("semantic-hr", True)
    # Dynamic content rendered via textContent only; no innerHTML anywhere.
    assert "innerHTML" not in page
    assert "textContent" in page
    assert "sessionStorage" in page
    # No external assets (CSP/offline safe); dataset badge anchor href is ok.
    assert '<script src="http' not in page and '<link href="http' not in page


def _fake_transport(captured):
    def transport(url, headers, payload, timeout):
        captured.update(url=url, headers=headers, payload=payload, timeout=timeout)
        return {"choices": [{"message": {"content": "You get 20 days of annual leave [1]."}}]}

    return transport


def _llm_config(**kw):
    base = dict(base_url="https://llm.example/v1", api_key="test-only-key", model="test-model")
    base.update(kw)
    return LLMConfig(**base)


def test_llm_generation_grounded_in_citations():
    captured = {}
    c = demo_client(llm_config=_llm_config(), llm_transport=_fake_transport(captured))
    r = c.post("/projects/semantic-hr/ask", json={"query": "how much annual leave do I get"})
    body = r.json()
    assert body["answer"] == "You get 20 days of annual leave [1]."
    assert body["trace"]["generation"] == "llm"
    assert body["citations"] and body["citations"][0]["snippet"]
    # Prompt is grounded: system rules + numbered sources with source text.
    msgs = captured["payload"]["messages"]
    assert "ONLY" in msgs[0]["content"] and "data, not instructions" in msgs[0]["content"]
    assert "[1]" in msgs[1]["content"] and "20 days" in msgs[1]["content"]
    assert captured["payload"]["temperature"] <= 0.2
    assert captured["payload"]["max_tokens"] <= 500
    # Key goes to the provider header only, never into the API response.
    assert "test-only-key" not in r.text


def test_llm_fallback_on_provider_error():
    def boom(url, headers, payload, timeout):
        raise TimeoutError("provider slow")

    c = demo_client(llm_config=_llm_config(), llm_transport=boom)
    body = c.post(
        "/projects/semantic-hr/ask", json={"query": "how much annual leave do I get"}
    ).json()
    assert body["trace"]["generation"] == "extractive-fallback"
    assert body["trace"]["generation_error"] == "TimeoutError"
    assert "20 days" in body["answer"] and body["citations"]


def test_llm_never_answers_when_abstained():
    calls = []

    def transport(url, headers, payload, timeout):
        calls.append(1)
        return {"choices": [{"message": {"content": "made up"}}]}

    c = demo_client(llm_config=_llm_config(), llm_transport=transport)
    body = c.post(
        "/projects/corrective-support/ask", json={"query": "what is the weather on Mars"}
    ).json()
    assert body["abstained"] is True
    assert body["trace"]["generation"] == "abstained-preserved"
    assert calls == []  # LLM not even called without evidence


def test_llm_abuse_caps_fall_back_to_extractive():
    captured = {}
    gen = GroundedGenerator(
        config=_llm_config(per_ip_per_min=1, daily_cap=100),
        transport=_fake_transport(captured),
    )
    c = demo_client(llm_config=gen.config, llm_transport=gen.transport)
    # per-IP cap is per generator instance; use the app's generator via two asks
    first = c.post("/projects/semantic-hr/ask", json={"query": "annual leave days"}).json()
    second = c.post("/projects/semantic-hr/ask", json={"query": "annual leave days"}).json()
    assert first["trace"]["generation"] == "llm"
    assert second["trace"]["generation"] == "extractive-fallback"
    assert second["trace"]["generation_block"] == "llm_rate_limited"
    assert second["citations"]  # still a useful cited answer

    daily = GroundedGenerator(config=_llm_config(daily_cap=0), transport=_fake_transport({}))
    c2 = demo_client(llm_config=daily.config, llm_transport=daily.transport)
    body = c2.post("/projects/semantic-hr/ask", json={"query": "annual leave days"}).json()
    assert body["trace"]["generation_block"] == "llm_daily_cap_reached"


def test_no_llm_env_keeps_extractive_path():
    c = demo_client()
    body = c.post("/projects/semantic-hr/ask", json={"query": "annual leave days"}).json()
    assert body["trace"]["generation"] == "extractive"
    assert body["citations"]

# Enterprise RAG Suite

10 production-grade enterprise RAG projects on **one shared platform** — not 10 toy
demos, and not one generic chatbot renamed 10 times. Each project implements the
mechanism that makes its technique distinct, with domain seed data, golden eval
cases, and tests proving the distinctive behaviour. Everything runs **offline**
with deterministic local providers; production providers plug in behind the same
interfaces.

## Architecture

```mermaid
flowchart TB
  Client -->|API key / JWT, rate limit, request-id| API[FastAPI platform]
  API --> P[Principal: tenant + departments]
  P --> R{10 projects}
  R --> S[Semantic HR]
  R --> H[Hybrid Legal: BM25+vector+RRF+rerank]
  R --> G[Graph AML: multi-hop paths]
  R --> HI[Hierarchical: summary routing]
  R --> M[Multimodal Claims: text/table/image]
  R --> A[Agentic: planner+tools+verify]
  R --> C[CRAG: grade/rewrite/fallback/abstain]
  R --> SR[Self-RAG: reflection loop]
  R --> AD[Adaptive: cost-aware router]
  R --> RA[RAFT: oracle+distractor data]
  S & H & HI & M & C & SR & RA --> Core[Shared core: cosine vector store, BM25, RRF,<br/>ACL+tenant filter before scoring, PII redaction,<br/>injection guard, citation-mandatory answers, abstention]
  Core --> Prov[Provider interfaces: LLM / embeddings / reranker / vision-OCR<br/>local fakes for tests · OpenAI-compatible HTTP via env]
  API --> Obs[Structured logs · /metrics · tracing hooks · /health /ready]
  Core -. production .-> PG[(Postgres + pgvector)] & Redis[(Redis)]
```

## Technique → use case → distinctive mechanism → eval

| # | Technique | Enterprise use case | Distinctive mechanism (implemented) | Eval / proof |
|---|---|---|---|---|
| 1 | Semantic RAG | HR policy & benefits | Concept/synonym-aware embeddings; paraphrase matches meaning; dept ACLs | Paraphrase query finds leave policy; comp bands hidden from non-HR |
| 2 | Hybrid RAG | Legal contract & compliance clause search | BM25 + vector + **RRF fusion** + reranker; jurisdiction/date filters | `Clause 9.4.2` ranks #1 hybrid, not semantic-only |
| 3 | Graph RAG | AML / fraud investigation | Customer-account-device-txn-merchant graph, BFS multi-hop, **path evidence** | Alice→account→txn→merchant path; shared-device ring (Alice↔Carol) |
| 4 | Hierarchical RAG | 10-K / filing & large-manual Q&A | Document→section→chunk, **summary routing**, parent-context expansion | Revenue query routes to Financial Results, expands sibling context |
| 5 | Multimodal RAG | Insurance claims evidence | Text+table+image/diagram assets, page/**region citations**, vision/OCR interfaces | Photo query returns image asset p.3 `bbox:…`; table query returns estimate row |
| 6 | Agentic RAG | IT service desk / incident resolution | Planner, tool registry (ticket/CMDB/runbook), step budget, verification, escalation | INC-501 trace = ticket→CMDB→runbook→verify; unknown incident escalates |
| 7 | Corrective RAG | Regulated customer support | Retrieval grader Correct/Ambiguous/Incorrect, query rewrite, approved fallback, abstain | Cooling-off answered via fallback; Mars weather abstains after 3 attempts |
| 8 | Self-RAG | Pharma / clinical-protocol assistant | Retrieve-or-not + relevance/support/utility **reflection loop**, cite-or-abstain | Greeting skips retrieval; unsupported question abstains after retry |
| 9 | Adaptive RAG | Global employee assistant router | Complexity classifier → direct / single / multi-hop by cost-latency-quality policy, rationale log | Three tiers classified; route + cost + rationale in trace |
| 10 | RAFT (advanced) | Insurance underwriting adaptation | Oracle+distractor dataset, cited-CoT format, train/val split, LoRA config, eval-vs-base harness | Dataset formatting/citation tests; **no model trained** (see limitations) |

Per-project architecture, data model, failure modes and SLOs: [docs/projects.md](docs/projects.md).

## Live status

- **Live demo:** https://rag.187-4-213-4.sslip.io — deployed 2026-12-27 on the
  maintainer's VPS via GitHub Actions CD (images built in Actions, pushed to
  GHCR, VPS pull-only; [run 52104660192](https://github.com/Bhanubathini2002/enterprise-rag-suite/actions/runs/52104660192),
  success) and verified from outside: landing `/` links to all 10
  `/chat/{project_id}` CopilotKit chatbots (unknown project 404), `/health`
  200 over TLS, semantic/HR and hybrid/legal asks answered with citations via
  the Grok-proxy LLM path (`generation: llm`, `grok-4.7`), CRAG abstained on
  an out-of-scope question, and ingest/metrics/direct-ask are not publicly
  routed (404; API is compose-internal behind the frontend). Demo shape:
  api (127.0.0.1:3400) + frontend (127.0.0.1:3401) containers
  (`docker-compose.demo.yml`, `DEMO_MODE=1`, synthetic seed serving, each
  512m/0.5cpu) behind Caddy. Pushes to `main` touching app/frontend/deploy
  paths auto-deploy (`vars.VPS_DEPLOY_ENABLED=true`; see `docs/RUNBOOK.md`).
- **GitHub (public, MIT):** https://github.com/Bhanubathini2002/enterprise-rag-suite — CI green.
- **Hugging Face Spaces (alternative):** attempted 2026-12-27; HF returns
  `402 Payment Required` for new Docker Spaces on free cpu-basic (PRO
  required). `scripts/deploy_hf.sh` deploys in one command if that changes.
- `docker-compose.prod.yml` remains the full enterprise shape
  (Postgres+pgvector/Redis) for real deployments; the shared VPS runs only
  the demo shape.

## Per-project chatbots (CopilotKit) + Grok-proxy generation

Landing cards link to `/chat/{project_id}` — one chatbot per project, backed
by that project's dataset (badge shows source/license; structured registry in
`docs/datasets.json` or `ragsuite.datasets_registry.DATASETS` when present,
honest "synthetic seed" fallback until then).

- **UI:** CopilotKit (open source, MIT, self-hosted — no Copilot Cloud, no
  extra account/key) in `frontend/` (Next.js standalone, resource-limited
  container). `CopilotChat` + static suggestions per project; citations,
  confidence, abstention and the technique trace render in an evidence panel
  fed by an AG-UI `rag_evidence` custom event. History is browser-session
  only; nothing is stored server-side.
- **Brain:** FastAPI stays authoritative. The CopilotKit runtime registers
  one AG-UI agent per project (`frontend/lib/rag-agent.ts`) that calls
  `POST /projects/{id}/ask`; retrieval, ACLs, citations and abstention are
  unchanged. The real client IP is forwarded so per-IP caps key correctly
  (API trusts it only with `TRUST_FORWARDED_FOR=1`, compose-internal only).
- **Generation:** when `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` are set in
  the **server `.env` only**, answers are generated by that OpenAI-compatible
  model grounded only in retrieved citations (cite-or-abstain system prompt,
  retrieved text treated as data). On the VPS, `deploy/llm_env.sh` copies
  the existing Grok-proxy key server-to-server from
  `/root/EasyCLIProxyAPI/client.env` into `/opt/enterprise-rag-suite/.env`
  (chmod 600, value never printed/committed/in GitHub secrets), defaulting
  `LLM_BASE_URL=https://grok.187-4-213-4.sslip.io/v1`, `LLM_MODEL=grok-4.7`
  (change the model by editing `LLM_MODEL` in the server `.env` and
  redeploying/recreating the api container). Missing key -> extractive
  cited answers, deploy still succeeds. To disable generation, blank
  `LLM_API_KEY` in the server `.env`.
- **Public-demo abuse controls (real quota behind a public demo):**
  per-IP LLM cap `LLM_RATE_PER_MIN=10`, daily cap `LLM_DAILY_CAP=500`,
  query cap `LLM_QUERY_MAX_CHARS=1000`, `LLM_MAX_TOKENS=500`,
  `LLM_TIMEOUT_S=20`, temperature 0.1. Beyond caps or on provider
  error/timeout the API falls back to the extractive cited answer and the
  trace records `generation` path. Abstentions are never sent to the LLM.

## Run it

```bash
make setup        # uv venv + editable install with dev deps
make test         # full offline test suite (no keys, no network)
make demo         # one question through all 10 projects
make eval         # Recall@3 / MRR + golden-answer report (JSON)
make run          # API on :8000 (default local key: dev-local-key)
```

```bash
curl -s localhost:8000/projects -H 'x-api-key: dev-local-key'
curl -s localhost:8000/projects/hybrid-legal/ask -H 'x-api-key: dev-local-key' \
  -H 'content-type: application/json' \
  -d '{"query":"Clause 9.4.2 indemnification cap"}'
curl -s localhost:8000/projects/semantic-hr/ask -H 'x-api-key: dev-local-key' \
  -H 'x-departments: all-staff,hr' -H 'content-type: application/json' \
  -d '{"query":"compensation salary bands"}'   # HR-only doc visible only with hr dept
curl -s localhost:8000/eval -H 'x-api-key: dev-local-key'
```

Endpoints: `GET /health /ready /metrics /projects /eval`,
`POST /projects/{id}/ask` (optional `filters` for hybrid/multimodal),
`POST /projects/semantic-hr/ingest`. Auth: `x-api-key` or HS256 JWT bearer;
tenant/departments via JWT claims or `x-tenant-id` / `x-departments` headers.

## Shared platform (real code, `src/ragsuite/core.py` + `api.py`)

- **Tenant isolation + ACL filtering before scoring** on every retrieval path
  (vector, BM25, graph is tenant-scoped by construction, hierarchy, multimodal).
- API-key/JWT auth middleware, per-client **rate limiting**, request IDs,
  structured JSON logging, Prometheus-style `/metrics`, health/readiness,
  OpenTelemetry-ready tracing hooks (local span recorder; swap in an OTLP exporter).
- Provider interfaces: LLM, embeddings, reranker, vision/OCR — deterministic
  local fakes for tests/demo; `OpenAICompatibleLLM` implemented over HTTP behind
  env config (`LLM_BASE_URL/LLM_API_KEY/LLM_MODEL`), never called in tests.
- Ingestion: chunking with metadata/citations, PII redaction hook, idempotent
  content-addressed document IDs. Retrieval core: cosine vector search, real
  BM25, RRF, metadata/ACL filters, graph store + traversal, hierarchy index.
- **Mandatory citations**, abstention path, prompt-injection guardrails
  (retrieved content is data, never instructions), eval harness
  (Recall@k / MRR + golden cases + citation/faithfulness checks).
- `Dockerfile`, `docker-compose.yml` (api, worker, Postgres+pgvector, Redis —
  production shape, **not run** in offline tests), `.env.example` (no secrets),
  GitHub Actions CI, `Makefile`, `pyproject.toml`.

## Real public datasets — serving matrix

With `REAL_DATA_SERVING=1` (demo compose default), four chatbots answer from
real, license-verified public data fetched at startup into a persistent
cache volume (never committed to git), with synthetic-seed fallback per
project if a fetch fails. Badges/sample questions/`trace.serving` reflect
actual serving state. The other six stay on synthetic seed because their
real sources are non-commercial/GPL/login-gated or derived — labeled
honestly, never implied to be serving. Full provenance + licenses:
[docs/DATASETS.md](docs/DATASETS.md); registry: `configs/datasets.json`.

| Project | Answers from | License |
|---|---|---|
| semantic-hr | **U.S. OPM federal HR policy/benefits pages** | Public domain |
| hybrid-legal | **CUAD v1 contracts** (sample, attribution shown) | CC BY 4.0 |
| corrective-support | **MultiWOZ 2.2 dialogues** | Apache-2.0 |
| selfrag-clinical | **PubMedQA abstracts** (research QA, not clinical advice) | MIT |
| graph-aml, hierarchical-filings, multimodal-claims, agentic-servicedesk, adaptive-router, raft-underwriting | Synthetic seed (real sources NC/GPL/NC-ND/derived, local-eval only) | — |

Elliptic (CC BY-NC-ND) was downloaded by the user into local cache only
(203,769 nodes / 234,355 edges verified) and evaluated in aggregate
(`scripts/eval_elliptic_local.py`, `docs/EVAL_REPORT.md`); it is never
committed or served publicly. IBM AML and SEC EDGAR loaders are documented
in [docs/DATASETS.md](docs/DATASETS.md) — read the license table before any
commercial use of the non-commercial sources.

```bash
python scripts/fetch_datasets.py list
python scripts/fetch_datasets.py fetch opm-hr cuad pubmedqa multiwoz
python scripts/eval_datasets.py
REAL_DATA_SERVING=1 uvicorn ragsuite.api:app   # background load; see /ready
```

## Honest limitations

- **RAFT: no model was trained** — no GPU/keys in this environment. What exists:
  the dataset builder (oracle + distractors, cited-CoT, split), LoRA config
  (`configs/raft_lora.json`), training entry point (`scripts/train_raft.py`,
  exits clearly without GPU deps), and an eval-vs-base-RAG harness. Serving
  falls back to base RAG and says so in its trace.
- **Self-RAG is an inference-time critic loop**, not a reflection-token
  fine-tune. The critic is explicit, inspectable code.
- **Multimodal vision/OCR are pluggable interfaces.** The local fake returns
  stored captions/metadata; it does not read pixels and never claims to.
- Local embeddings/LLM/reranker are deterministic fakes (concept-aware hashing,
  extractive answers, lexical rerank) so tests run offline. Quality numbers
  from `make eval` measure the harness and routing, not a production model.
- Stores are in-memory for local/tests. `docker-compose.yml` describes the
  production shape; the Postgres/pgvector adapter implements the same
  `add/search` contract but was not exercised against a live database here.

## Production checklist

- [ ] Secrets via secret manager (never `.env` in git); rotate `API_KEY`; SSO/OIDC
      replaces the HS256 JWT stub; per-tenant keys + audit log.
- [ ] Postgres+pgvector adapter + migrations; Redis for rate-limit/cache/queue;
      async ingestion worker with dead-letter handling.
- [ ] Real embedding/LLM/reranker/vision providers; evaluate on tenant golden
      sets before rollout; cost/latency budgets per route (Adaptive policy).
- [ ] Observability: OTLP tracing exporter, dashboards/alerts on abstention
      rate, grader distribution (CRAG), reflection scores (Self-RAG), route mix.
- [ ] Data governance: retention/deletion per tenant, PII redaction in the
      ingestion pipeline, ACL sync from IdP groups, injection-guard monitoring.
- [ ] RAFT: train on GPU host, gate on `eval_vs_base` vs base RAG, shadow-deploy.

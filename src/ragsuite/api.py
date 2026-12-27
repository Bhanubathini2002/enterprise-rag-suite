"""FastAPI platform: auth (API key + JWT stub), rate limiting, request IDs,
structured logging, metrics, health/readiness, tenant/ACL principal building."""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import PROJECT_META, build_registry
from .core import Metrics, Principal, Tracer, ingest, verify_jwt_hs256
from .evalharness import run_golden_eval, run_retrieval_eval
from .generation import GroundedGenerator, LLMConfig
from .serving import RealDataServing
from .ui import INFO_BY_ID, chat_html, dataset_info, landing_html, sample_questions

log = logging.getLogger("ragsuite")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(message)s")


class AskRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    filters: dict | None = None


class IngestRequest(BaseModel):
    source: str
    title: str
    text: str
    departments: list[str] = []
    section: str = ""


class RateLimiter:
    def __init__(self, limit: int = 60, window_s: int = 60):
        self.limit, self.window, self.hits = limit, window_s, defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        q = self.hits[key]
        while q and q[0] < now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


def create_app(
    api_key: str | None = None,
    jwt_secret: str | None = None,
    rate_limit: int = 60,
    demo_mode: bool | None = None,
    llm_config: LLMConfig | None = None,
    llm_transport=None,
    real_data_serving: bool | None = None,
    serving_fetchers: dict | None = None,
    serving_cache_dir=None,
) -> FastAPI:
    demo = demo_mode if demo_mode is not None else os.environ.get("DEMO_MODE", "") == "1"
    app = FastAPI(title="Enterprise RAG Suite", version="0.1.0")
    registry = build_registry()
    metrics, tracer, limiter = Metrics(), Tracer(), RateLimiter(rate_limit)
    expected_key = api_key if api_key is not None else os.environ.get("API_KEY", "dev-local-key")
    secret = jwt_secret if jwt_secret is not None else os.environ.get("JWT_SECRET", "")
    app.state.registry, app.state.metrics = registry, metrics
    generator = GroundedGenerator(
        config=llm_config if llm_config is not None else LLMConfig.from_env(),
        transport=llm_transport,
    )
    app.state.generator = generator
    # Real-data serving: background fetch/load, synthetic seed until a
    # project flips to real (see ragsuite.serving license gate).
    serving = RealDataServing(
        registry, cache_dir=serving_cache_dir,
        enabled=real_data_serving, fetchers=serving_fetchers,
    )
    app.state.serving = serving
    serving.start_background()
    trust_forwarded = os.environ.get("TRUST_FORWARDED_FOR", "") == "1"

    def client_ip(request: Request) -> str:
        # Only trust X-Forwarded-For when explicitly enabled (API reachable
        # solely via our frontend/Caddy on the same host/compose network).
        if trust_forwarded:
            fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            if fwd:
                return fwd
        return request.client.host if request.client else "anon"

    @app.middleware("http")
    async def platform(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        start = time.time()
        if int(request.headers.get("content-length") or 0) > 16384:
            return JSONResponse({"error": "request too large", "request_id": rid}, status_code=413)
        # Chat pages are static shells (no data); the ask endpoint stays
        # rate-limited in demo / authenticated otherwise.
        public = ("/health", "/ready", "/", "/docs", "/openapi.json", "/redoc")
        is_public = request.url.path in public or request.url.path.startswith("/chat/")
        if demo and request.url.path in ("/metrics",) or demo and request.url.path.endswith("/ingest"):
            return JSONResponse({"error": "disabled in demo mode", "request_id": rid}, status_code=403)
        if demo and not is_public:
            if not limiter.allow("demo:" + client_ip(request)):
                metrics.inc("rate_limited_total")
                return JSONResponse({"error": "rate limited", "request_id": rid}, status_code=429)
        elif not is_public:
            auth = request.headers.get("authorization", "")
            claims = verify_jwt_hs256(auth[7:], secret) if secret and auth.startswith("Bearer ") else None
            if claims:
                request.state.claims = claims
            elif request.headers.get("x-api-key") != expected_key:
                metrics.inc("auth_failures_total")
                return JSONResponse({"error": "unauthorized", "request_id": rid}, status_code=401)
            client = request.headers.get("x-api-key") or (claims or {}).get("sub", "anon")
            if not limiter.allow(str(client)):
                metrics.inc("rate_limited_total")
                return JSONResponse({"error": "rate limited", "request_id": rid}, status_code=429)
        tracer.span("http.request", path=request.url.path, request_id=rid)
        response = await call_next(request)
        ms = (time.time() - start) * 1000
        metrics.inc("requests_total", path=request.url.path, status=str(response.status_code))
        metrics.observe(request.url.path, ms)
        log.info(
            json.dumps(
                {
                    "request_id": rid,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round(ms, 1),
                }
            )
        )
        response.headers["x-request-id"] = rid
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["x-frame-options"] = "DENY"
        response.headers["referrer-policy"] = "no-referrer"
        response.headers["content-security-policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'"
        )
        return response

    def principal(request: Request) -> Principal:
        claims = getattr(request.state, "claims", {}) or {}
        return Principal(
            tenant_id="acme" if demo else claims.get("tenant") or request.headers.get("x-tenant-id", "acme"),
            user_id=claims.get("sub") or request.headers.get("x-user-id", "demo-user"),
            departments=tuple(
                claims.get("departments")
                or [
                    d.strip()
                    for d in request.headers.get("x-departments", "all-staff").split(",")
                    if d.strip()
                ]
            ),
        )

    @app.get("/", response_class=HTMLResponse)
    def landing():
        return landing_html(demo, serving.summary())

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        # Ready = API serving (synthetic seed at minimum). Real-data load
        # state is detail, never a blocker: health must not hang on fetch.
        return {"status": "ready", "projects": len(registry), "serving": serving.summary()}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics_ep():
        return metrics.prometheus()

    @app.get("/chat/{project_id}", response_class=HTMLResponse)
    def chat_page(project_id: str):
        page = chat_html(project_id, demo, serving.states[project_id].to_dict() if project_id in serving.states else None)
        if page is None:
            raise HTTPException(404, f"unknown project {project_id}")
        return page

    @app.get("/projects")
    def projects():
        return [
            {
                "id": i,
                "technique": t,
                "use_case": u,
                "chat_url": f"/chat/{i}",
                "dataset": dataset_info(i, serving.states[i].to_dict()),
            }
            for i, t, u in PROJECT_META
        ]

    @app.get("/projects/{project_id}")
    def project_meta(project_id: str):
        info = INFO_BY_ID.get(project_id)
        if info is None or project_id not in registry:
            raise HTTPException(404, f"unknown project {project_id}")
        return {
            "id": project_id,
            "technique": info["technique"],
            "use_case": info["use_case"],
            "problem": info["problem"],
            "how": info["how"],
            "why": info["why"],
            "chat_url": f"/chat/{project_id}",
            "suggested_questions": sample_questions(project_id, serving.states[project_id].to_dict()),
            "dataset": dataset_info(project_id, serving.states[project_id].to_dict()),
            "serving": serving.states[project_id].to_dict(),
            "llm_generation": generator.enabled,
        }

    @app.post("/projects/{project_id}/ask")
    def ask(project_id: str, body: AskRequest, request: Request):
        project = registry.get(project_id)
        if project is None:
            raise HTTPException(404, f"unknown project {project_id}")
        p = principal(request)
        tracer.span("project.ask", project=project_id, tenant=p.tenant_id)
        if body.filters and project_id in ("hybrid-legal", "multimodal-claims"):
            ans = project.ask(body.query, p, filters=body.filters)
        else:
            ans = project.ask(body.query, p)
        ans.trace["serving"] = serving.states[project_id].to_dict()
        ans = generator.generate(ans, client=client_ip(request))
        metrics.inc("asks_total", project=project_id, abstained=str(ans.abstained).lower())
        metrics.inc("generation_total", path=str(ans.trace.get("generation", "extractive")))
        return ans.to_dict()

    @app.post("/projects/semantic-hr/ingest")
    def ingest_doc(body: IngestRequest, request: Request):
        p = principal(request)
        chunks = ingest(
            registry["semantic-hr"].store,
            tenant=p.tenant_id,
            source=body.source,
            title=body.title,
            text=body.text,
            departments=tuple(body.departments),
            section=body.section,
        )
        return {
            "ingested_chunks": len(chunks),
            "doc_id": chunks[0].doc_id if chunks else None,
            "tenant": p.tenant_id,
        }

    @app.get("/eval")
    def eval_ep():
        return {"retrieval": run_retrieval_eval(registry), "golden": run_golden_eval(registry)}

    return app


app = create_app()

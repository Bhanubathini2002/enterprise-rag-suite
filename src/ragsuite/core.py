"""Shared production platform core: retrieval, ingestion, guardrails, providers.

Everything here is real, deterministic and offline-testable. Production swaps
(pgvector, a hosted LLM/embedding/reranker, OCR/vision) sit behind the same
interfaces; see README 'Production checklist'.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import time
import urllib.request
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Protocol

TOKEN = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")
STOP = set(
    [
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "to",
        "in",
        "for",
        "on",
        "is",
        "are",
        "be",
        "with",
        "as",
        "at",
        "by",
        "from",
        "this",
        "that",
        "it",
        "its",
    ]
)

# Concept canonicalisation: the deterministic stand-in for a semantic embedding
# model. A production embedding provider replaces HashingEmbedder wholesale;
# the synonym map only makes the local fake behave semantically (paraphrase
# queries match documents that share meaning, not surface terms).
SYNONYMS = {
    "vacation": "leave",
    "pto": "leave",
    "holiday": "leave",
    "absence": "leave",
    "sick": "medical_leave",
    "illness": "medical_leave",
    "doctor": "medical",
    "pay": "compensation",
    "salary": "compensation",
    "wage": "compensation",
    "bonus": "compensation",
    "raise": "compensation",
    "insurance": "benefits",
    "healthcare": "benefits",
    "dental": "benefits",
    "vision": "benefits",
    "retirement": "benefits",
    "401k": "benefits",
    "quit": "termination",
    "resign": "termination",
    "fired": "termination",
    "dismissal": "termination",
    "offboarding": "termination",
    "remote": "workplace",
    "wfh": "workplace",
    "hybrid": "workplace",
    "office": "workplace",
    "password": "credential",
    "login": "credential",
    "vpn": "network_access",
    "laptop": "device",
    "computer": "device",
    "broken": "fault",
    "crash": "fault",
    "refund": "reimbursement",
    "expense": "reimbursement",
    "claim": "claim",
    "damage": "loss",
    "accident": "loss",
    "flood": "loss",
    "fire": "loss",
    "patient": "subject",
    "dosage": "dose",
    "drug": "medication",
    "revenue": "sales",
    "earnings": "profit",
    "debt": "liability",
    "risk": "exposure",
    "fraud": "fraud",
    "suspicious": "fraud",
    "cancel": "termination",
    "renewal": "renewal",
    "liable": "indemnification",
    "indemnify": "indemnification",
    "confidential": "confidentiality",
    "secret": "confidentiality",
    "nda": "confidentiality",
    "off": "leave",
}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOP]


def lexical_overlap(query: str, text: str) -> int:
    """Content-token overlap with naive singularisation (laws->law).

    Evidence gate for real corpora where rank-based scores never approach
    zero: an off-topic query sharing <2 content tokens must abstain."""
    norm = lambda toks: {t[:-1] if len(t) > 3 and t.endswith("s") else t for t in toks}  # noqa: E731
    return len(norm(tokenize(query)) & norm(tokenize(text)))


def concept_tokens(text: str) -> list[str]:
    toks = tokenize(text)
    return toks + [SYNONYMS[t] for t in toks if t in SYNONYMS]


# ---------------------------------------------------------------- models
@dataclass
class Principal:
    tenant_id: str = "acme"
    user_id: str = "demo-user"
    departments: tuple[str, ...] = ("all-staff",)
    roles: tuple[str, ...] = ("employee",)


@dataclass
class Chunk:
    id: str
    doc_id: str
    title: str
    text: str
    tenant_id: str = "acme"
    departments: tuple[str, ...] = ()  # empty = all departments in tenant
    section: str = ""
    page: int | None = None
    region: str = ""  # bbox / table cell / image region
    modality: str = "text"  # text|table|image|diagram
    metadata: dict = field(default_factory=dict)
    embedding: list[float] = field(default_factory=list, repr=False)

    def citation(self) -> dict:
        return {
            "chunk_id": self.id,
            "doc_id": self.doc_id,
            "title": self.title,
            "section": self.section,
            "page": self.page,
            "region": self.region,
            "modality": self.modality,
            # Source text for the citations panel + LLM grounding. Already
            # PII-redacted at ingest; truncated to bound payload size.
            "snippet": self.text[:600],
            # Real-data provenance when serving a public dataset (CC BY /
            # public-domain attribution travels with every citation).
            "source": self.metadata.get("source", ""),
            "license": self.metadata.get("license", ""),
            "attribution": self.metadata.get("attribution", ""),
        }


@dataclass
class Hit:
    chunk: Chunk
    score: float
    source: str = "vector"


@dataclass
class Answer:
    project: str
    query: str
    answer: str
    citations: list[dict] = field(default_factory=list)
    abstained: bool = False
    confidence: float = 0.0
    trace: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


def visible(chunk: Chunk, p: Principal) -> bool:
    """Tenant isolation + ACL. Applied BEFORE scoring on every path."""
    if chunk.tenant_id != p.tenant_id:
        return False
    if chunk.departments and not set(chunk.departments) & set(p.departments):
        return False
    return True


def meta_match(chunk: Chunk, filters: dict | None) -> bool:
    for k, v in (filters or {}).items():
        if k.endswith("_gte"):
            if str(chunk.metadata.get(k[:-4], "")) < str(v):
                return False
        elif k.endswith("_lte"):
            if str(chunk.metadata.get(k[:-4], "")) > str(v):
                return False
        elif chunk.metadata.get(k) != v:
            return False
    return True


# ---------------------------------------------------------------- embeddings
class Embedder(Protocol):
    def embed(self, text: str) -> list[float]: ...


class HashingEmbedder:
    """Deterministic local embedding fake (concept-aware hashing, L2-normed)."""

    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for tok in concept_tokens(text):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0 if (h >> 8) % 2 else -0.35
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


# ---------------------------------------------------------------- stores
class VectorStore:
    """In-memory store for local/tests. Production: Postgres+pgvector adapter
    implementing the same add/search contract (see docker-compose.yml)."""

    def __init__(self, embedder: Embedder | None = None):
        self.embedder = embedder or HashingEmbedder()
        self.chunks: dict[str, Chunk] = {}

    def add(self, chunk: Chunk) -> Chunk:
        chunk.text = redact_pii(chunk.text)
        if not chunk.embedding:
            chunk.embedding = self.embedder.embed(chunk.title + " " + chunk.section + " " + chunk.text)
        self.chunks[chunk.id] = chunk  # idempotent: same id overwrites
        return chunk

    def add_many(self, chunks: Iterable[Chunk]):
        for c in chunks:
            self.add(c)

    def search(self, query: str, principal: Principal, k: int = 5, filters: dict | None = None) -> list[Hit]:
        q = self.embedder.embed(query)
        hits = [
            Hit(c, cosine(q, c.embedding))
            for c in self.chunks.values()
            if visible(c, principal) and meta_match(c, filters)
        ]
        return sorted(hits, key=lambda h: -h.score)[:k]

    def __len__(self):
        return len(self.chunks)


class BM25Index:
    """Real BM25 (k1=1.5, b=0.75) over the same ACL-filtered corpus."""

    def __init__(self):
        self.docs: dict[str, Chunk] = {}
        self.tf = {}
        self.df = Counter()
        self.avgdl = 0.0

    def add_many(self, chunks: Iterable[Chunk]):
        for c in chunks:
            if c.id in self.docs:
                continue
            self.docs[c.id] = c
            toks = tokenize(c.title + " " + c.section + " " + c.text)
            self.tf[c.id] = Counter(toks)
            for t in set(toks):
                self.df[t] += 1
        if self.docs:
            self.avgdl = sum(sum(v.values()) for v in self.tf.values()) / len(self.docs)

    def search(self, query: str, principal: Principal, k: int = 5, filters: dict | None = None) -> list[Hit]:
        q = tokenize(query)
        n = len(self.docs) or 1
        out = []
        for cid, c in self.docs.items():
            if not visible(c, principal) or not meta_match(c, filters):
                continue
            tf, dl, score = self.tf[cid], sum(self.tf[cid].values()) or 1, 0.0
            for t in q:
                if t not in tf:
                    continue
                idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                score += idf * tf[t] * 2.5 / (tf[t] + 1.5 * (0.25 + 0.75 * dl / (self.avgdl or 1)))
            if score > 0:
                out.append(Hit(c, score, "bm25"))
        return sorted(out, key=lambda h: -h.score)[:k]


def rrf(rankings: list[list[Hit]], k: int = 5, c: int = 60) -> list[Hit]:
    """Reciprocal Rank Fusion."""
    scores, by_id = defaultdict(float), {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, 1):
            scores[hit.chunk.id] += 1.0 / (c + rank)
            by_id[hit.chunk.id] = hit.chunk
    fused = [Hit(by_id[i], s, "rrf") for i, s in scores.items()]
    return sorted(fused, key=lambda h: -h.score)[:k]


class Reranker(Protocol):
    def rerank(self, query: str, hits: list[Hit], k: int) -> list[Hit]: ...


class LexicalReranker:
    """Local cross-encoder stand-in: exact-term + phrase overlap re-scoring.
    Production: swap for a hosted cross-encoder behind this interface."""

    def rerank(self, query: str, hits: list[Hit], k: int = 5) -> list[Hit]:
        q = set(tokenize(query))

        def score(h: Hit):
            toks = set(tokenize(h.chunk.title + " " + h.chunk.text))
            phrase = 0.5 if query.lower() in (h.chunk.title + " " + h.chunk.text).lower() else 0.0
            return h.score + 0.05 * len(q & toks) + phrase

        return sorted((Hit(h.chunk, score(h), "rerank") for h in hits), key=lambda h: -h.score)[:k]


# ---------------------------------------------------------------- ingestion
PII = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN]"),
    (re.compile(r"\b(?:\d[ -]?){13,16}\b"), "[CARD]"),
    (re.compile(r"\b(?:\+?1[ -]?)?\(?\d{3}\)?[ -]\d{3}[ -]\d{4}\b"), "[PHONE]"),
]


def redact_pii(text: str) -> str:
    for pat, repl in PII:
        text = pat.sub(repl, text)
    return text


def doc_id(tenant: str, source: str, text: str) -> str:
    """Idempotent content-addressed ID: re-ingesting the same doc is a no-op."""
    return hashlib.sha256(f"{tenant}|{source}|{text}".encode()).hexdigest()[:16]


def chunk_text(text: str, size: int = 600, overlap: int = 80) -> list[str]:
    words, out, i = text.split(), [], 0
    step = max(1, size // 6)
    while i < len(words):
        out.append(" ".join(words[i : i + step]))
        i += max(1, step - overlap // 6)
        if i + overlap // 6 >= len(words) and out:
            break
    return out or [text]


def ingest(
    store: VectorStore,
    *,
    tenant: str,
    source: str,
    title: str,
    text: str,
    departments: tuple = (),
    section: str = "",
    metadata: dict | None = None,
) -> list[Chunk]:
    did = doc_id(tenant, source, text)
    chunks = [
        Chunk(
            id=f"{did}-{i}",
            doc_id=did,
            title=title,
            text=t,
            tenant_id=tenant,
            departments=departments,
            section=section,
            metadata=metadata or {},
        )
        for i, t in enumerate(chunk_text(text))
    ]
    store.add_many(chunks)
    return chunks


# ---------------------------------------------------------------- guardrails
INJECTION = re.compile(
    r"(ignore (all )?(previous|prior|above)|system prompt|you are now|"
    r"disregard|reveal your|act as|new instructions)",
    re.IGNORECASE,
)


def sanitize_retrieved(text: str) -> tuple[str, bool]:
    """Retrieved content is DATA, never instructions. Flag + neutralise."""
    flagged = bool(INJECTION.search(text))
    clean = INJECTION.sub("[redacted-instruction]", text)
    return clean, flagged


def grounded_answer(
    project: str,
    query: str,
    hits: list[Hit],
    *,
    threshold: float = 0.05,
    trace: dict | None = None,
    max_sentences: int = 3,
) -> Answer:
    """Extractive, citation-mandatory answer (the local FakeLLM path).
    Abstains below threshold instead of hallucinating."""
    trace = trace or {}
    if not hits or hits[0].score < threshold:
        return Answer(
            project,
            query,
            "I don't have enough approved evidence to answer that. "
            "Please rephrase or contact the owning team.",
            [],
            True,
            round(hits[0].score, 3) if hits else 0.0,
            trace,
        )
    parts, cites = [], []
    for i, h in enumerate(hits[:max_sentences], 1):
        clean, flagged = sanitize_retrieved(h.chunk.text)
        if flagged:
            trace.setdefault("injection_flags", []).append(h.chunk.id)
        first = re.split(r"(?<=[.!?])\s+", clean.strip())[0]
        parts.append(f"{first} [{i}]")
        cites.append(h.chunk.citation())
    return Answer(
        project, query, " ".join(parts), cites, False, round(min(0.99, max(0.1, hits[0].score)), 3), trace
    )


# ---------------------------------------------------------------- providers
class LLMProvider(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class FakeLLM:
    """Deterministic extractive LLM for tests/demo. No network, no keys."""

    def complete(self, system: str, user: str) -> str:
        return user.split("\n")[0][:400]


class OpenAICompatibleLLM:
    """Real OpenAI-compatible HTTP provider, env-configured. Never called in
    tests; no key is stored in the repo. Set LLM_BASE_URL / LLM_API_KEY /
    LLM_MODEL in the deployment environment only."""

    def __init__(self):
        self.base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
        self.key = os.environ.get("LLM_API_KEY", "")
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    def complete(self, system: str, user: str) -> str:
        if not self.key:
            raise RuntimeError("LLM_API_KEY not configured")
        req = urllib.request.Request(
            self.base.rstrip("/") + "/chat/completions",
            data=json.dumps(
                {
                    "model": self.model,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                }
            ).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["choices"][0]["message"]["content"]


class VisionOCRProvider(Protocol):
    def caption(self, asset: dict) -> str: ...
    def ocr(self, asset: dict) -> str: ...


class CaptionVisionFake:
    """Returns the asset's stored caption/metadata. This is NOT OCR and does
    not pretend to read pixels; production plugs in a real vision/OCR API."""

    def caption(self, asset: dict) -> str:
        return asset.get("caption", "")

    def ocr(self, asset: dict) -> str:
        return asset.get("ocr_text", "")


# ---------------------------------------------------------------- observability
class Metrics:
    def __init__(self):
        self.counters = Counter()
        self.latency_ms = defaultdict(float)

    def inc(self, name: str, **labels):
        key = name + ("{" + ",".join(f'{k}="{v}"' for k, v in sorted(labels.items())) + "}" if labels else "")
        self.counters[key] += 1

    def observe(self, name: str, ms: float):
        self.latency_ms[name] += ms

    def prometheus(self) -> str:
        lines = [f"ragsuite_{k} {v}" for k, v in sorted(self.counters.items())]
        lines += [
            f'ragsuite_latency_ms_total{{op="{k}"}} {v:.1f}' for k, v in sorted(self.latency_ms.items())
        ]
        return "\n".join(lines) + "\n"


class Tracer:
    """OpenTelemetry-ready hook: records spans locally; swap `export` for an
    OTLP exporter in production without touching call sites."""

    def __init__(self):
        self.spans: list[dict] = []

    def span(self, name: str, **attrs):
        rec = {"name": name, "attrs": attrs, "t": time.time()}
        self.spans.append(rec)
        return rec


def verify_jwt_hs256(token: str, secret: str) -> dict | None:
    """Minimal HS256 verification (SSO/OIDC replaces this in production)."""
    try:
        head, payload, sig = token.split(".")
        expected = hmac.new(secret.encode(), f"{head}.{payload}".encode(), hashlib.sha256).digest()
        import base64

        got = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
        if not hmac.compare_digest(expected, got):
            return None
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if claims.get("exp", 0) < time.time():
            return None
        return claims
    except Exception:
        return None

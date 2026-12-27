"""Real-data serving: license-gated, cache-backed, synthetic fallback.

Only sources whose license allows public/commercial serving are fetched and
served by default (OPM public domain, CUAD CC BY 4.0, MultiWOZ Apache-2.0,
PubMedQA MIT + research-only disclaimer). NC/GPL/NC-ND sources
(FinanceBench, support tickets, Elliptic, ChartQA, SciFact) are NEVER served
publicly: those projects keep synthetic seed serving with an honest badge,
unless an operator explicitly sets REAL_DATA_LOCAL_ONLY=1 AND provides a
locally fetched cache (local/research use only, still never committed).

Mechanics:
- Enabled with REAL_DATA_SERVING=1 (demo compose sets it; local/tests off).
- Fetch happens in a background thread at startup; /health never blocks.
  Until a project flips to ``real``, it answers from the synthetic seed and
  its badge says so. Fetch failure -> synthetic fallback, state recorded.
- Data caches outside git (RAGSUITE_DATA_DIR, a named volume in demo
  compose) as normalized JSONL + manifest.json with SHA-256. A cached file
  is served only if its hash matches the manifest; mismatch -> refetch.
- Serving state is the single source of truth for UI badges, sample
  questions and answer traces (``trace.serving``).
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .core import BM25Index, Chunk, VectorStore, redact_pii
from .datasets import (
    ACCESSED,
    OPM_PAGES,
    REGISTRY,
    RealRecord,
    load_cuad,
    load_multiwoz,
    load_opm_page,
    load_pubmedqa,
    records_from_jsonl,
    records_to_jsonl,
    sha256_bytes,
)

log = logging.getLogger("ragsuite.serving")
UA = "enterprise-rag-suite/1.0 (real-data serving fetch; contact via GitHub repo)"
MAX_FETCH_BYTES = 64 * 1024 * 1024  # CUAD_v1.json is ~40 MB; hard cap above it


@dataclass(frozen=True)
class ServingPolicy:
    project: str
    source_id: str | None  # None = synthetic-only project
    public: bool  # license allows public/commercial serving
    disclaimer: str = ""
    note: str = ""


# The license gate. ``public=False`` sources must never be served publicly.
POLICIES: dict[str, ServingPolicy] = {
    p.project: p
    for p in [
        ServingPolicy(
            "semantic-hr", "opm-hr", True,
            note="U.S. federal-employee HR policy (public domain), not a private company handbook.",
        ),
        ServingPolicy("hybrid-legal", "cuad", True, note="CC BY 4.0 — attribution shown in badge/citations."),
        ServingPolicy(
            "graph-aml", "elliptic", False,
            note="CC BY-NC-ND 4.0 + Kaggle login: local/research eval only, never served publicly.",
        ),
        ServingPolicy(
            "hierarchical-filings", "financebench", False,
            note="CC BY-NC 4.0: eval-only. EDGAR needs a declared SEC contact (pending).",
        ),
        ServingPolicy(
            "multimodal-claims", "chartqa", False,
            note="GPL-3.0: not served publicly; images never redistributed.",
        ),
        ServingPolicy(
            "agentic-servicedesk", "support-tickets", False,
            note="CC BY-NC 4.0 + undocumented provenance: not served publicly.",
        ),
        ServingPolicy("corrective-support", "multiwoz", True, note="Apache-2.0 dialogues."),
        ServingPolicy(
            "selfrag-clinical", "pubmedqa", True,
            disclaimer="Research QA over published abstracts — not clinical advice.",
            note="MIT dataset; abstracts retain publisher rights, research use with disclaimer.",
        ),
        ServingPolicy(
            "adaptive-router", None, False,
            note="Derived labels inherit mixed source licenses; router serves synthetic seed.",
        ),
        ServingPolicy(
            "raft-underwriting", None, False,
            note="Derived RAFT sets are training/eval artifacts; serving stays base synthetic RAG.",
        ),
    ]
}

# Real answerable sample questions per real-served project (used only while
# that project is actually serving real data; synthetic questions otherwise).
REAL_QUESTIONS: dict[str, list[str]] = {
    "semantic-hr": [
        "How much paid parental leave can a federal employee take after a birth or placement?",
        "When can a newly eligible federal employee enroll in FEHB health benefits?",
        "How is the FERS basic annuity computed from high-3 salary and years of service?",
    ],
    "hybrid-legal": [
        "What does the contract say about governing law?",
        "Highlight the parts of this contract related to termination for convenience",
        "What confidentiality obligations does the contract impose?",
    ],
    "corrective-support": [
        "I'm looking for a local place to dine in the centre that serves chinese food.",
        "My husband and I are celebrating our anniversary and want to find a great place to stay in town.",
        "I need a taxi to come to backstreet bistro by 19:30.",
    ],
    "selfrag-clinical": [
        "Do mitochondria play a role in remodelling lace plant leaves during programmed cell death?",
        "Landolt C and snellen e acuity: differences in strabismus amblyopia?",
        "Is adjustment for reporting heterogeneity necessary in sleep disorders?",
    ],
}


def source_allowed_publicly(source_id: str) -> bool:
    """License gate: True only for the four public-serving sources."""
    return any(p.source_id == source_id and p.public for p in POLICIES.values())


@dataclass
class ProjectServing:
    project: str
    source_id: str | None
    state: str = "synthetic"  # synthetic | loading | real | fallback
    records: int = 0
    chunks: int = 0
    detail: str = ""
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        policy = POLICIES[self.project]
        return {
            "project": self.project,
            "source": self.source_id,
            "state": self.state,
            "records": self.records,
            "chunks": self.chunks,
            "detail": self.detail,
            "public_license": policy.public,
            "disclaimer": policy.disclaimer,
            "note": policy.note,
        }


# ------------------------------------------------------------------- fetch
def _http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_FETCH_BYTES + 1)
        if len(data) > MAX_FETCH_BYTES:
            raise ValueError(f"fetch exceeds {MAX_FETCH_BYTES} byte cap: {url}")
        if r.headers.get("Content-Encoding") == "gzip":
            import gzip

            data = gzip.decompress(data)
        return data


def _hf_rows(dataset: str, config: str, split: str, limit: int) -> list[dict]:
    rows: list[dict] = []
    while len(rows) < limit:
        n = min(100, limit - len(rows))
        url = "https://datasets-server.huggingface.co/rows?" + urllib.parse.urlencode(
            {"dataset": dataset, "config": config, "split": split, "offset": len(rows), "length": n}
        )
        batch = [r["row"] for r in json.loads(_http_get(url)).get("rows", [])]
        if not batch:
            break
        rows.extend(batch)
        time.sleep(0.2)
    return rows


def fetch_opm(cache: Path) -> list[RealRecord]:
    records = []
    for title, url in OPM_PAGES:
        try:
            records.append(load_opm_page(title, url, _http_get(url).decode("utf-8", "ignore")))
        except Exception as e:  # one page down must not sink the corpus
            log.warning(json.dumps({"serving_fetch_skip": "opm-hr", "page": title, "error": str(e)[:200]}))
        time.sleep(0.5)
    if not records:
        raise RuntimeError("all OPM pages failed")
    return records


def fetch_cuad(cache: Path) -> list[RealRecord]:
    raw = cache / "CUAD_v1.json"
    if not raw.exists():
        raw.write_bytes(
            _http_get(
                "https://huggingface.co/datasets/theatticusproject/cuad/resolve/main/CUAD_v1/CUAD_v1.json",
                timeout=300,
            )
        )
    contracts = int(os.environ.get("REAL_DATA_CUAD_CONTRACTS", "20"))
    return load_cuad(json.loads(raw.read_text()), max_contracts=max(1, contracts))


def fetch_multiwoz(cache: Path) -> list[RealRecord]:
    data = json.loads(
        _http_get("https://github.com/budzianowski/multiwoz/raw/master/data/MultiWOZ_2.2/dev/dialogues_001.json")
    )
    return load_multiwoz(data)[:100]


def fetch_pubmedqa(cache: Path) -> list[RealRecord]:
    return load_pubmedqa(_hf_rows("qiaojin/PubMedQA", "pqa_labeled", "train", 100))


# Only public-license sources have fetchers. NC/GPL/NC-ND sources are
# deliberately absent: there is no code path that downloads them for serving.
FETCHERS = {
    "opm-hr": fetch_opm,
    "cuad": fetch_cuad,
    "multiwoz": fetch_multiwoz,
    "pubmedqa": fetch_pubmedqa,
}


def serving_chunks(source_id: str, records: list[RealRecord]) -> list[Chunk]:
    """Unique chunks to index for serving, per source shape.

    CUAD records each carry every window of their contract (thousands of
    chunks); serving indexes the expert-labeled relevant windows only and
    the badge discloses the sample. MultiWOZ chunks carry the user turn so
    a support question can retrieve its dialogue.
    """
    by_id: dict[str, Chunk] = {}
    for r in records:
        if source_id == "cuad":
            wanted = set(r.relevant_chunk_ids)
            chosen = [c for c in r.chunks if c.id in wanted]
        elif source_id == "multiwoz":
            chosen = [
                Chunk(
                    id=c.id, doc_id=c.doc_id, title=c.title,
                    text=redact_pii(f"User asked: {r.query}\nAssistant: {r.answer}"),
                    section=c.section, metadata=dict(c.metadata),
                )
                for c in r.chunks
            ]
        else:
            chosen = r.chunks
        for c in chosen:
            by_id.setdefault(c.id, c)
    return list(by_id.values())


class RealDataServing:
    """Owns serving state + background load; projects read ``state`` only."""

    def __init__(
        self,
        registry: dict,
        cache_dir: Path | None = None,
        enabled: bool | None = None,
        local_only: bool | None = None,
        fetchers: dict | None = None,
    ):
        self.registry = registry
        self.cache = Path(
            cache_dir
            or os.environ.get("RAGSUITE_DATA_DIR", Path.home() / ".cache/enterprise-rag-suite/datasets")
        )
        self.enabled = enabled if enabled is not None else os.environ.get("REAL_DATA_SERVING", "") == "1"
        self.local_only = (
            local_only if local_only is not None else os.environ.get("REAL_DATA_LOCAL_ONLY", "") == "1"
        )
        self.fetchers = fetchers if fetchers is not None else FETCHERS
        self.states: dict[str, ProjectServing] = {
            pid: ProjectServing(pid, POLICIES[pid].source_id) for pid in registry
        }
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------- policy
    def eligible(self, project: str) -> bool:
        policy = POLICIES[project]
        if not self.enabled or policy.source_id is None:
            return False
        if policy.public:
            return policy.source_id in self.fetchers or self._cache_file(policy.source_id).exists()
        # NC/GPL/NC-ND: only with explicit local flag + pre-fetched local cache.
        return self.local_only and self._cache_file(policy.source_id).exists()

    def _cache_file(self, source_id: str) -> Path:
        return self.cache / f"{source_id}.jsonl"

    # --------------------------------------------------------------- load
    def _load_cached(self, source_id: str) -> list[RealRecord] | None:
        """Serve from cache only when manifest hash verifies."""
        path, manifest_path = self._cache_file(source_id), self.cache / "manifest.json"
        if not path.exists() or not manifest_path.exists():
            return None
        try:
            manifest = json.loads(manifest_path.read_text())
            payload = path.read_bytes()
            entry = manifest.get(source_id) or {}
            if entry.get("sha256") != sha256_bytes(payload):
                log.warning(json.dumps({"serving_cache_hash_mismatch": source_id}))
                return None
            return records_from_jsonl(payload.decode())
        except Exception as e:
            log.warning(json.dumps({"serving_cache_unreadable": source_id, "error": str(e)[:200]}))
            return None

    def _store_cache(self, source_id: str, records: list[RealRecord]) -> None:
        self.cache.mkdir(parents=True, exist_ok=True)
        payload = records_to_jsonl(records).encode()
        self._cache_file(source_id).write_bytes(payload)
        manifest_path = self.cache / "manifest.json"
        manifest = {}
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text())
            except Exception:
                manifest = {}
        src = REGISTRY[source_id]
        manifest[source_id] = {
            "source": src.url, "license": src.license, "attribution": src.attribution,
            "revision": src.revision, "accessed": ACCESSED, "records": len(records),
            "chunks": len({c.id for r in records for c in r.chunks}),
            "sha256": sha256_bytes(payload), "file": str(self._cache_file(source_id)),
        }
        manifest_path.write_text(json.dumps(manifest, indent=2))

    def load_project(self, project: str) -> ProjectServing:
        """Synchronous load for one project (background thread calls this)."""
        state = self.states[project]
        policy = POLICIES[project]
        if not self.eligible(project):
            state.state = "synthetic"
            state.detail = (
                "real-data serving disabled" if not self.enabled
                else policy.note or "synthetic seed serving"
            )
            return state
        state.state, state.detail = "loading", "fetching real dataset"
        try:
            records = self._load_cached(policy.source_id)
            if records is None:
                if policy.source_id not in self.fetchers:
                    raise RuntimeError("no public fetcher and no verified local cache")
                records = self.fetchers[policy.source_id](self.cache)
                if not records:
                    raise RuntimeError("fetcher returned no records")
                self._store_cache(policy.source_id, records)
            chunks = serving_chunks(policy.source_id, records)
            if not chunks:
                raise RuntimeError("no serving chunks in dataset")
            self._install(project, chunks)
            state.state = "real"
            state.records, state.chunks = len(records), len(chunks)
            state.detail = f"answering from {REGISTRY[policy.source_id].name}"
        except Exception as e:
            state.state = "fallback"
            state.detail = f"real-data load failed ({str(e)[:160]}); synthetic seed serving"
            log.warning(json.dumps({"serving_fallback": project, "error": str(e)[:300]}))
        state.updated_at = time.time()
        return state

    def _install(self, project: str, chunks: list[Chunk]) -> None:
        """Swap the project's retrieval corpus to real chunks, preserving
        its technique (hybrid keeps BM25+vector; CRAG keeps grade/rewrite
        with an empty approved-fallback so it abstains rather than mixing
        synthetic answers into a real-serving badge)."""
        proj = self.registry[project]
        store = VectorStore()
        store.add_many(chunks)
        if project == "semantic-hr":
            proj.store = store
        elif project == "hybrid-legal":
            bm25 = BM25Index()
            bm25.add_many(chunks)
            proj.store, proj.bm25 = store, bm25
        elif project == "corrective-support":
            proj.primary, proj.fallback = store, VectorStore()
        elif project == "selfrag-clinical":
            proj.store = store
        elif hasattr(proj, "store"):
            proj.store = store
        elif hasattr(proj, "primary"):
            proj.primary = store
        elif hasattr(proj, "chunk_store"):
            proj.chunk_store = store
        else:
            raise RuntimeError(f"no installable store for {project}")
        proj.serving_source = POLICIES[project].source_id

    def start_background(self) -> None:
        if not self.enabled or self._thread is not None:
            for pid in self.states:
                if not self.enabled:
                    self.states[pid].detail = "real-data serving disabled; synthetic seed serving"
            return
        for pid in self.states:
            if self.eligible(pid):
                self.states[pid].state = "loading"
                self.states[pid].detail = "fetching real dataset; synthetic seed serving meanwhile"
            else:
                self.states[pid].detail = POLICIES[pid].note or "synthetic seed serving"

        def run() -> None:
            for pid in list(self.states):
                if self.eligible(pid):
                    self.load_project(pid)

        self._thread = threading.Thread(target=run, name="real-data-serving", daemon=True)
        self._thread.start()

    def summary(self) -> dict:
        return {pid: s.to_dict() for pid, s in self.states.items()}

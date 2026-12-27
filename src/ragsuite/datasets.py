"""Real public dataset registry + loaders (opt-in; synthetic seed stays default).

Provenance rules enforced here and in docs/DATASETS.md:
- No dataset is bundled in git. Fetch scripts cache outside the repo.
- Licenses were verified against publisher/HF cards on 2026-12-27; where
  sources conflict, the most restrictive reading wins (see ``commercial``).
- Login-gated sources are loader-only: the user downloads under their own
  account and points the loader at local files. No credentials in code/chat.
- Every loader redacts PII (core.redact_pii) and stamps source/license/
  attribution metadata + ACL defaults onto chunks.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import re
from collections import Counter, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .core import Chunk, redact_pii

ACCESSED = "2026-12-27"


@dataclass(frozen=True)
class DatasetSource:
    id: str
    project: str
    name: str
    url: str
    license: str
    attribution: str
    login_required: bool
    login_detail: str = ""
    commercial: str = "yes"  # yes | no | caution
    redistribution: str = "fetch-only; do not commit data"
    size_note: str = ""
    pii_risk: str = "low"
    revision: str = ""
    accessed: str = ACCESSED
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


REGISTRY: dict[str, DatasetSource] = {
    s.id: s
    for s in [
        DatasetSource(
            id="opm-hr",
            project="semantic-hr",
            name="U.S. OPM federal HR policy & benefits pages (leave, FEHB, FERS, holidays, paid parental leave)",
            url="https://www.opm.gov/policy-data-oversight/pay-leave/reference-materials/handbooks/",
            license="U.S. Government work — public domain under 17 U.S.C. 105 (contractor/third-party embedded material excluded)",
            attribution="U.S. Office of Personnel Management (OPM)",
            login_required=False,
            commercial="yes",
            redistribution="public domain; fetch-only here for freshness, attribution retained",
            size_note="Curated OPM/USAJOBS help pages fetched as HTML text; see fetch script page list",
            pii_risk="low — public policy guidance, no employee records",
            notes="Closest lawful real HR corpus: no redistributable private-sector HR policy dataset with clear provenance/license was found (HF HR QA sets are MIT-tagged but company-specific/unverified provenance). Federal-employee policy, not a private company handbook — label it as such in UI.",
        ),
        DatasetSource(
            id="scifact",
            project="semantic-hr",
            name="BEIR SciFact (semantic retrieval benchmark; HR corpus stays synthetic — no legit public HR policy corpus found)",
            url="https://huggingface.co/datasets/BeIR/scifact",
            license="CC BY-SA 4.0 per HF card; BEIR paper lists CC BY-NC 2.0 for SciFact — conflict, treat as non-commercial",
            attribution="Wadden et al. 2020 (SciFact); Thakur et al. 2021 (BEIR)",
            login_required=False,
            commercial="caution",
            size_note="5,183 corpus docs, 1,109 queries, qrels test 339 rows; ~4.6 MB parquet",
            revision="b3b5335604bf5ee3c4447671af975ea25143d4f5",
            notes="Benchmark eval only, kept separate from HR use case. Abstracts retain publisher rights.",
        ),
        DatasetSource(
            id="cuad",
            project="hybrid-legal",
            name="CUAD v1 — Contract Understanding Atticus Dataset",
            url="https://huggingface.co/datasets/theatticusproject/cuad",
            license="CC BY 4.0 (commercial + non-commercial, attribution required); underlying contracts are public SEC EDGAR filings, no warranty on their status",
            attribution="The Atticus Project, CUAD v1 (Hendrycks et al. 2021)",
            login_required=False,
            commercial="yes",
            redistribution="CC BY 4.0 allows redistribution with attribution; still fetch-only here to keep repo small",
            size_note="510 contracts, 13,000+ labels, 41 clause categories; CUAD_v1.json ~40 MB, full repo ~159 MB",
            pii_risk="medium — notice clauses may name business contacts; loaders redact email/phone",
            notes="SQuAD-style QA with expert clause spans = real retrieval labels.",
        ),
        DatasetSource(
            id="elliptic",
            project="graph-aml",
            name="Elliptic Bitcoin transaction graph",
            url="https://www.kaggle.com/datasets/ellipticco/elliptic-data-set",
            license="CC BY-NC-ND 4.0 (non-commercial, no derivatives) per Kaggle card — HF mirrors tagging MIT are wrong, do not use them",
            attribution="Elliptic; Weber et al. 2019",
            login_required=True,
            login_detail="Kaggle account (free) + accept dataset terms; download elliptic_txs_{classes,edgelist,features}.csv locally",
            commercial="no",
            size_note="203,769 tx nodes, 234,355 edges; ~697 MB total (features dominate; loader needs classes+edgelist ~8 MB)",
            notes="Loader-only. Never commit data or derivatives.",
        ),
        DatasetSource(
            id="ibm-aml",
            project="graph-aml",
            name="IBM Transactions for Anti-Money Laundering (AMLworld, synthetic)",
            url="https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml",
            license="CDLA-Sharing-1.0 for data (IBM/AML-Data repo code is Apache-2.0)",
            attribution="Altman et al., NeurIPS 2023 Datasets & Benchmarks; IBM Research",
            login_required=True,
            login_detail="Kaggle account (free); download e.g. HI-Small_Trans.csv locally",
            commercial="caution",
            size_note="HI-Small ~5M transactions; larger splits to ~180M — sample locally, never commit",
            pii_risk="low — fully synthetic, no real individuals",
            notes="Loader-only. Synthetic but realistic; label it synthetic in reports.",
        ),
        DatasetSource(
            id="edgar",
            project="hierarchical-filings",
            name="SEC EDGAR 10-K filings (primary source)",
            url="https://www.sec.gov/edgar",
            license="Public filings; SEC fair-access policy applies (declared User-Agent with contact, <=10 req/s total)",
            attribution="U.S. SEC EDGAR; cite company + accession number per filing",
            login_required=False,
            commercial="caution",
            size_note="Per-filing; fetch script pulls one latest 10-K text sample by CIK",
            pii_risk="low-medium — filings can contain officer/contact details; redaction applied",
            notes="Fetch requires SEC_USER_AGENT='Your Name you@example.com' env (contact, not a credential).",
        ),
        DatasetSource(
            id="financebench",
            project="hierarchical-filings",
            name="FinanceBench open sample (150 QA over real filings)",
            url="https://huggingface.co/datasets/PatronusAI/financebench",
            license="CC BY-NC 4.0 — non-commercial only; full 10,231-question set is licensed via Patronus AI",
            attribution="Patronus AI et al. 2023, FinanceBench",
            login_required=False,
            commercial="no",
            size_note="150 public QA with evidence strings; jsonl ~0.96 MB",
            revision="e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
            notes="Eval-only, opt-in. Do not train commercial models on it or commit rows.",
        ),
        DatasetSource(
            id="chartqa",
            project="multimodal-claims",
            name="ChartQA (chart image QA; insurance-claims-specific public set with clear license not found)",
            url="https://huggingface.co/datasets/HuggingFaceM4/ChartQA",
            license="GPL-3.0 per HF card",
            attribution="Masry et al. 2022, ChartQA",
            login_required=False,
            commercial="caution",
            size_note="~28k QA; parquet ~964 MB total — fetch samples via rows API only",
            revision="b605b6e08b57faf4359aeb2fe6a3ca595f99b6c5",
            notes="Loader keeps query/label/modality metadata; images are not redistributed. RVL-CDIP rejected: license 'other', ~38 GB.",
        ),
        DatasetSource(
            id="support-tickets",
            project="agentic-servicedesk",
            name="Customer Support Tickets (multi-lang; Incident/Technical Support subset for IT desk)",
            url="https://huggingface.co/datasets/Tobi-Bueck/customer-support-tickets",
            license="CC BY-NC 4.0 — non-commercial only",
            attribution="Tobi-Bueck customer-support-tickets (HF)",
            login_required=False,
            commercial="no",
            size_note="61,765 rows; CSVs ~53 MB total — sample via rows API",
            pii_risk="medium — ticket bodies may contain names/placeholders; redaction applied, treat as untrusted",
            revision="ddf1c81a5475992c4fa6752bf1e8b4e31f07bbeb",
            notes="Provenance/generation process not fully documented on card; report as public corpus, not verified real tickets.",
        ),
        DatasetSource(
            id="multiwoz",
            project="corrective-support",
            name="MultiWOZ 2.2 task-oriented dialogues",
            url="https://github.com/budzianowski/multiwoz",
            license="Apache-2.0 per HF card pfb30/multi_woz_v22 (repo code MIT)",
            attribution="Budzianowski et al. 2018; Zang et al. 2020 (2.2)",
            login_required=False,
            commercial="yes",
            size_note="~10,438 dialogues; fetch samples single dialogue JSON files from GitHub",
            pii_risk="low — crowdsourced, fictional bookings",
            notes="Dialogue structure/support-flow eval; not a regulated-support outcome corpus.",
        ),
        DatasetSource(
            id="pubmedqa",
            project="selfrag-clinical",
            name="PubMedQA pqa_labeled (expert yes/no/maybe over PubMed abstracts)",
            url="https://huggingface.co/datasets/qiaojin/PubMedQA",
            license="MIT (dataset); underlying abstracts retain publisher rights",
            attribution="Jin et al. 2019, PubMedQA",
            login_required=False,
            commercial="caution",
            size_note="1,000 expert-labeled; labeled parquet ~1.08 MB (artificial/unlabeled splits not fetched)",
            revision="9001f2853fb87cab8d220904e0de81ac6973b318",
            notes="Research QA only — NOT clinical advice. Keep medical disclaimer in any UI/report.",
        ),
        DatasetSource(
            id="adaptive-derived",
            project="adaptive-router",
            name="Complexity-labeled queries derived from the real queries above",
            url="",
            license="Inherits each source query's license; derived labels are this repo's MIT code output, queries not committed",
            attribution="Derived in-repo from CUAD/FinanceBench/SciFact/PubMedQA/support queries",
            login_required=False,
            commercial="caution",
            notes="Heuristic tiers (direct/single/multi-hop) documented in classify_complexity; not human labels.",
        ),
        DatasetSource(
            id="raft-derived",
            project="raft-underwriting",
            name="RAFT oracle/distractor sets derived from CUAD (CC BY 4.0) / FinanceBench (CC BY-NC, eval-only)",
            url="",
            license="CUAD-derived: CC BY 4.0 with attribution. FinanceBench-derived: CC BY-NC 4.0, non-commercial eval only",
            attribution="The Atticus Project (CUAD); Patronus AI (FinanceBench)",
            login_required=False,
            commercial="caution",
            notes="No insurance-underwriting QA corpus with clear license found; do not claim underwriting training data is real.",
        ),
    ]
}


def sources_for_project(project: str) -> list[DatasetSource]:
    return [s for s in REGISTRY.values() if s.project == project]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _meta(source_id: str, **kw) -> dict:
    s = REGISTRY[source_id]
    return {"source": source_id, "license": s.license, "attribution": s.attribution, **kw}


def make_chunk(source_id: str, cid: str, doc_id: str, title: str, text: str, **kw) -> Chunk:
    kw.setdefault("metadata", {})
    kw["metadata"] = {**_meta(source_id), **kw["metadata"]}
    return Chunk(id=cid, doc_id=doc_id, title=redact_pii(title), text=redact_pii(text), **kw)


@dataclass
class RealRecord:
    """Normalized real-data record: a query, gold answer/label, evidence chunks."""

    id: str
    project: str
    source: str
    query: str
    answer: str = ""
    label: str = ""
    relevant_chunk_ids: list[str] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "RealRecord":
        chunks = [Chunk(**{**c, "departments": tuple(c.get("departments") or ())}) for c in d.pop("chunks", [])]
        return cls(chunks=chunks, **d)


# ------------------------------------------------------------------ loaders
def load_scifact(corpus_rows: list[dict], query_rows: list[dict], qrels: list[tuple[str, str, int]]) -> list[RealRecord]:
    chunks = {
        str(r["_id"]): make_chunk("scifact", f"scifact-{r['_id']}", f"scifact-{r['_id']}", r.get("title", ""), r.get("text", ""))
        for r in corpus_rows
    }
    rel: dict[str, list[str]] = {}
    for qid, cid, score in qrels:
        if score > 0 and str(cid) in chunks:
            rel.setdefault(str(qid), []).append(f"scifact-{cid}")
    out = []
    for q in query_rows:
        qid = str(q["_id"])
        if qid in rel:
            out.append(
                RealRecord(
                    id=f"scifact-q{qid}",
                    project="semantic-hr",
                    source="scifact",
                    query=q.get("text", ""),
                    relevant_chunk_ids=rel[qid],
                    chunks=[chunks[cid.removeprefix("scifact-")] for cid in rel[qid]],
                    metadata={"benchmark_only": True},
                )
            )
    return out


def parse_qrels_tsv(text: str) -> list[tuple[str, str, int]]:
    rows = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 3:
            rows.append((parts[0], parts[1], int(float(parts[2]))))
    return rows


def load_cuad(data: dict, max_contracts: int = 20, max_qa_per_contract: int = 8) -> list[RealRecord]:
    """CUAD_v1.json (SQuAD-style). Relevant chunk = chunk containing gold span."""
    out: list[RealRecord] = []
    for ci, article in enumerate(data.get("data", [])[:max_contracts]):
        title = article.get("title", f"contract-{ci}")
        for para in article.get("paragraphs", []):
            context = para.get("context", "")
            # 1200-char windows with offsets so spans map to chunks
            windows = [(i, context[i : i + 1200]) for i in range(0, max(1, len(context)), 1000)]
            chunks = [
                make_chunk(
                    "cuad",
                    f"cuad-{ci}-{wi}",
                    f"cuad-{ci}",
                    title,
                    text,
                    section=f"chars {start}-{start + len(text)}",
                    metadata={"char_start": start},
                )
                for wi, (start, text) in enumerate(windows)
            ]
            qa_done = 0
            for qa in para.get("qas", []):
                answers = qa.get("answers") or []
                if not answers or qa_done >= max_qa_per_contract:
                    continue
                ans = answers[0]
                start = int(ans.get("answer_start", 0))
                relevant = [c.id for c in chunks if c.metadata["char_start"] <= start < c.metadata["char_start"] + 1200]
                out.append(
                    RealRecord(
                        id=f"cuad-{ci}-{qa.get('id', qa_done)}",
                        project="hybrid-legal",
                        source="cuad",
                        query=qa.get("question", ""),
                        answer=redact_pii(ans.get("text", "")),
                        relevant_chunk_ids=relevant[:1],
                        chunks=chunks,
                        metadata={"contract": title},
                    )
                )
                qa_done += 1
    return out


def load_financebench(rows: list[dict]) -> list[RealRecord]:
    out = []
    for r in rows:
        evidence = r.get("evidence") or []
        if isinstance(evidence, str):
            try:
                evidence = json.loads(evidence.replace("'", '"'))
            except Exception:
                evidence = [{"evidence_text": evidence}]
        chunks = [
            make_chunk(
                "financebench",
                f"fb-{r.get('financebench_id')}-{i}",
                str(r.get("doc_name", "")),
                f"{r.get('company', '')} {r.get('doc_name', '')}",
                ev.get("evidence_text", "") if isinstance(ev, dict) else str(ev),
                page=(ev.get("evidence_page_num") if isinstance(ev, dict) else None),
                metadata={"doc_type": r.get("doc_type"), "doc_period": r.get("doc_period")},
            )
            for i, ev in enumerate(evidence)
        ]
        out.append(
            RealRecord(
                id=str(r.get("financebench_id")),
                project="hierarchical-filings",
                source="financebench",
                query=r.get("question", ""),
                answer=str(r.get("answer", "")),
                relevant_chunk_ids=[c.id for c in chunks],
                chunks=chunks,
                metadata={"question_type": r.get("question_type"), "noncommercial": True},
            )
        )
    return out


def load_pubmedqa(rows: list[dict]) -> list[RealRecord]:
    out = []
    for r in rows:
        ctx = r.get("context") or {}
        contexts = ctx.get("contexts", []) if isinstance(ctx, dict) else [str(ctx)]
        chunks = [
            make_chunk("pubmedqa", f"pqa-{r.get('pubid')}-{i}", f"pubmed-{r.get('pubid')}", "PubMed abstract context", t)
            for i, t in enumerate(contexts)
        ]
        out.append(
            RealRecord(
                id=f"pqa-{r.get('pubid')}",
                project="selfrag-clinical",
                source="pubmedqa",
                query=r.get("question", ""),
                answer=redact_pii(str(r.get("long_answer", ""))),
                label=str(r.get("final_decision", "")),
                relevant_chunk_ids=[c.id for c in chunks],
                chunks=chunks,
                metadata={"disclaimer": "research QA, not clinical advice"},
            )
        )
    return out


def load_chartqa(rows: list[dict]) -> list[RealRecord]:
    out = []
    for i, r in enumerate(rows):
        label = r.get("label")
        answer = ", ".join(label) if isinstance(label, list) else str(label or "")
        chunk = make_chunk(
            "chartqa",
            f"chartqa-{i}",
            f"chartqa-{i}",
            "Chart image (not redistributed)",
            f"ChartQA {r.get('human_or_machine', '')} chart; image held by source, query/label only in cache.",
            modality="image",
            region="chart",
            metadata={"image_redistributed": False},
        )
        out.append(
            RealRecord(
                id=f"chartqa-{i}",
                project="multimodal-claims",
                source="chartqa",
                query=r.get("query", ""),
                answer=answer,
                relevant_chunk_ids=[chunk.id],
                chunks=[chunk],
            )
        )
    return out


def load_support_tickets(rows: list[dict], english_only: bool = True) -> list[RealRecord]:
    out = []
    for i, r in enumerate(rows):
        if english_only and r.get("language") not in (None, "en"):
            continue
        chunk = make_chunk(
            "support-tickets",
            f"ticket-{i}",
            f"ticket-{i}",
            str(r.get("subject", "")),
            f"{r.get('body', '')}\nResolution: {r.get('answer', '')}",
            metadata={
                "type": r.get("type"),
                "queue": r.get("queue"),
                "priority": r.get("priority"),
                "noncommercial": True,
            },
        )
        out.append(
            RealRecord(
                id=f"ticket-{i}",
                project="agentic-servicedesk",
                source="support-tickets",
                query=f"{r.get('subject', '')} {str(r.get('body', ''))[:200]}",
                answer=redact_pii(str(r.get("answer", ""))),
                label=str(r.get("type", "")),
                relevant_chunk_ids=[chunk.id],
                chunks=[chunk],
            )
        )
    return out


def load_multiwoz(dialogues: list[dict]) -> list[RealRecord]:
    out = []
    for d in dialogues:
        turns = d.get("turns") or []
        user = [t.get("utterance", "") for t in turns if t.get("speaker") == "USER"]
        system = [t.get("utterance", "") for t in turns if t.get("speaker") == "SYSTEM"]
        if not user:
            continue
        did = str(d.get("dialogue_id", len(out)))
        chunk = make_chunk(
            "multiwoz",
            f"multiwoz-{did}",
            f"multiwoz-{did}",
            "MultiWOZ dialogue",
            " ".join(system),
            metadata={"services": d.get("services", [])},
        )
        out.append(
            RealRecord(
                id=f"multiwoz-{did}",
                project="corrective-support",
                source="multiwoz",
                query=user[0],
                answer=redact_pii(system[-1] if system else ""),
                relevant_chunk_ids=[chunk.id],
                chunks=[chunk],
            )
        )
    return out


def load_edgar_filing(text: str, *, company: str, accession: str, form: str = "10-K") -> list[RealRecord]:
    """Split a filing into Item sections -> hierarchical chunks."""
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"\s+", " ", clean)
    parts = re.split(r"(ITEM\s+\d+[A-Z]?\.\s+[A-Z][A-Z ,&\-]{3,80})", clean)
    chunks: list[Chunk] = []
    section = "preamble"
    for part in parts:
        if re.match(r"ITEM\s+\d", part or ""):
            section = part.strip()[:80]
            continue
        body = (part or "").strip()
        if len(body) < 200:
            continue
        for j in range(0, min(len(body), 6000), 1500):
            chunks.append(
                make_chunk(
                    "edgar",
                    f"edgar-{accession}-{len(chunks)}",
                    f"edgar-{accession}",
                    f"{company} {form} {accession}",
                    body[j : j + 1500],
                    section=section,
                    metadata={"company": company, "accession": accession, "form": form},
                )
            )
    return [
        RealRecord(
            id=f"edgar-{accession}",
            project="hierarchical-filings",
            source="edgar",
            query="",
            chunks=chunks,
            metadata={"sections": sorted({c.section for c in chunks})},
        )
    ]


# ------------------------------------------------------------------ graph
def load_elliptic_local(
    classes_csv: str | Path, edgelist_csv: str | Path, limit: int | None = 5000
) -> dict:
    """Local files only (Kaggle login). Returns nodes/edges/labels, no features.

    ``limit=None`` loads every labeled node (full local graph). The data is
    CC BY-NC-ND 4.0: local/research use only, never commit or serve it.
    """
    labels: dict[str, str] = {}
    with open(classes_csv, newline="") as f:
        for row in csv.DictReader(f):
            labels[str(row.get("txId"))] = str(row.get("class"))
            if limit is not None and len(labels) >= limit:
                break
    edges = []
    with open(edgelist_csv, newline="") as f:
        for row in csv.DictReader(f):
            a, b = str(row.get("txId1")), str(row.get("txId2"))
            if a in labels and b in labels:
                edges.append((a, b))
    return {"source": "elliptic", "nodes": labels, "edges": edges, "license": REGISTRY["elliptic"].license}


ELLIPTIC_LABELS = {"1": "illicit", "2": "licit", "unknown": "unknown"}


def elliptic_adjacency(edges: list[tuple[str, str]]) -> dict[str, set[str]]:
    """Undirected adjacency for investigation traversal (payment flow is
    directed, but analyst expansion follows links both ways)."""
    adj: dict[str, set[str]] = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    return adj


def k_hop_neighborhood(adj: dict[str, set[str]], seed: str, hops: int = 2) -> set[str]:
    """Nodes within ``hops`` undirected steps of ``seed`` (seed excluded)."""
    seen, frontier = {seed}, {seed}
    for _ in range(hops):
        frontier = {n for node in frontier for n in adj.get(node, ())} - seen
        seen |= frontier
        if not frontier:
            break
    return seen - {seed}


def elliptic_local_eval(graph: dict, max_seeds: int = 500) -> dict:
    """Aggregate-only local eval of a loaded Elliptic graph.

    Returns counts/metrics only — no node ids — so results can be reported
    without publishing derivatives of the CC BY-NC-ND data. Metrics are
    graph-homophily diagnostics (how strongly illicit nodes cluster), not a
    trained classifier and not comparable to the synthetic golden eval.
    """
    labels: dict[str, str] = graph["nodes"]
    edges: list[tuple[str, str]] = graph["edges"]
    adj = elliptic_adjacency(edges)
    dist = Counter(ELLIPTIC_LABELS.get(v, v) for v in labels.values())
    endpoints = set(adj)
    degrees = [len(adj.get(n, ())) for n in labels]

    # Undirected connected components over labeled nodes.
    unseen, components, largest = set(labels), 0, 0
    while unseen:
        components += 1
        queue, size = deque([unseen.pop()]), 0
        while queue:
            node = queue.popleft()
            size += 1
            for nxt in adj.get(node, ()):
                if nxt in unseen:
                    unseen.discard(nxt)
                    queue.append(nxt)
        largest = max(largest, size)

    illicit = sorted(n for n, v in labels.items() if v == "1")
    seeds = illicit[:max_seeds]
    hood1, hood2, precisions, reached = [], [], [], set()
    for seed in seeds:
        h1 = k_hop_neighborhood(adj, seed, 1)
        h2 = k_hop_neighborhood(adj, seed, 2)
        hood1.append(len(h1))
        hood2.append(len(h2))
        reached |= {n for n in h2 if labels.get(n) == "1"}
        labeled = [n for n in h2 if labels.get(n) in ("1", "2")]
        if labeled:
            precisions.append(sum(labels[n] == "1" for n in labeled) / len(labeled))

    # Ranking diagnostic: score labeled nodes by illicit-neighbor count.
    scored = sorted(
        ((sum(labels.get(n) == "1" for n in adj.get(node, ())), len(adj.get(node, ())), node)
         for node, v in labels.items() if v in ("1", "2")),
        key=lambda t: (-t[0], -t[1], t[2]),
    )
    total_illicit = max(1, len(illicit))
    hits, ap_sum = 0, 0.0
    for rank, (_, _, node) in enumerate(scored, 1):
        if labels[node] == "1":
            hits += 1
            ap_sum += hits / rank

    def mean(xs: list[float]) -> float:
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    return {
        "source": "elliptic",
        "license": graph.get("license", REGISTRY["elliptic"].license),
        "local_only": True,
        "nodes": len(labels),
        "edges": len(edges),
        "unique_edge_endpoints": len(endpoints),
        "isolated_nodes": sum(1 for d in degrees if d == 0),
        "label_distribution": dict(sorted(dist.items())),
        "mean_degree": mean([float(d) for d in degrees]),
        "max_degree": max(degrees, default=0),
        "components": components,
        "largest_component": largest,
        "illicit_seeds_evaluated": len(seeds),
        "mean_1hop_neighborhood": mean([float(x) for x in hood1]),
        "mean_2hop_neighborhood": mean([float(x) for x in hood2]),
        "mean_2hop_labeled_illicit_precision": mean(precisions),
        "illicit_reached_within_2hop_of_seeds": len(reached),
        "illicit_recall_within_2hop_of_seeds": round(len(reached) / total_illicit, 4),
        "illicit_neighbor_ranking": {
            "average_precision": round(ap_sum / total_illicit, 4),
            "precision@100": round(
                sum(labels[n] == "1" for _, _, n in scored[:100]) / max(1, min(100, len(scored))), 4
            ),
            "precision@1000": round(
                sum(labels[n] == "1" for _, _, n in scored[:1000]) / max(1, min(1000, len(scored))), 4
            ),
            "recall@1000": round(
                sum(labels[n] == "1" for _, _, n in scored[:1000]) / total_illicit, 4
            ),
            "note": "in-sample homophily diagnostic, not a classifier",
        },
    }


def load_ibm_aml_local(transactions_csv: str | Path, limit: int = 5000) -> dict:
    """Local file only (Kaggle login). Account graph + laundering labels."""
    edges, labels = [], {}
    with open(transactions_csv, newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if i >= limit:
                break
            src = row.get("Account") or row.get("From Account") or ""
            dst = row.get("Account.1") or row.get("To Account") or ""
            edges.append((str(src), str(dst)))
            labels[str(i)] = str(row.get("Is Laundering", ""))
    return {"source": "ibm-aml", "edges": edges, "labels": labels, "license": REGISTRY["ibm-aml"].license}


# ------------------------------------------------------------------ derived
_MULTI = re.compile(r"\b(compare|versus|vs\.?|and also|both|relationship|linked|across|trend|why)\b", re.I)
_DIRECT = re.compile(r"^(hi|hello|thanks|what is your name|who are you)\b", re.I)


def classify_complexity(query: str) -> str:
    """Adaptive-router tier heuristic for derived labels (not human gold)."""
    q = query.strip()
    if _DIRECT.search(q) or len(q.split()) <= 4:
        return "direct"
    if _MULTI.search(q) or len(q.split()) > 28 or q.count("?") > 1:
        return "multi-hop"
    return "single-retrieval"


def derive_adaptive(records: list[RealRecord]) -> list[dict]:
    return [
        {"query": r.query, "tier": classify_complexity(r.query), "source": r.source, "project": r.project}
        for r in records
        if r.query
    ]


def derive_raft(records: list[RealRecord], n_distractors: int = 3, seed: int = 42) -> list[dict]:
    """RAFT examples: oracle evidence chunk + shuffled distractors, cited answer."""
    rng = random.Random(seed)
    pool = [c for r in records for c in r.chunks if c.id in set(r.relevant_chunk_ids)]
    out = []
    for r in records:
        oracle = [c for c in r.chunks if c.id in set(r.relevant_chunk_ids)]
        if not oracle or not r.answer:
            continue
        distractors = [c for c in pool if c.id != oracle[0].id]
        rng.shuffle(distractors)
        docs = oracle[:1] + distractors[:n_distractors]
        rng.shuffle(docs)
        out.append(
            {
                "question": r.query,
                "documents": [{"id": c.id, "text": c.text[:1200], "oracle": c.id == oracle[0].id} for c in docs],
                "answer": r.answer,
                "citation": oracle[0].id,
                "source": r.source,
                "license": REGISTRY[r.source].license if r.source in REGISTRY else "",
            }
        )
    return out


def records_to_jsonl(records: list[RealRecord]) -> str:
    buf = io.StringIO()
    for r in records:
        buf.write(json.dumps(r.to_dict()) + "\n")
    return buf.getvalue()


def records_from_jsonl(text: str) -> list[RealRecord]:
    return [RealRecord.from_dict(json.loads(line)) for line in text.splitlines() if line.strip()]


OPM_PAGES = [
    ("OPM pay & leave handbooks index", "https://www.opm.gov/policy-data-oversight/pay-leave/reference-materials/handbooks/"),
    ("FEHB eligibility & enrollment", "https://www.opm.gov/healthcare-insurance/changes-in-health-coverage/eligibility-enrollment/"),
    ("FERS retirement information", "https://www.opm.gov/retirement-center/fers-information"),
    ("FERS annuity computation", "https://www.opm.gov/retirement-center/fers-information/computation/"),
    ("Federal holidays", "https://www.opm.gov/policy-data-oversight/pay-leave/Federal-holidays/"),
    ("Paid parental leave fact sheet", "https://www.opm.gov/policy-data-oversight/pay-leave/leave-administration/fact-sheets/paid-parental-leave"),
    ("Leaving federal service (benefits)", "https://www.opm.gov/healthcare-insurance/life-events/job/im-leaving-federal-service-not-retiring/"),
    ("Federal employee compensation package", "https://www.opm.gov/policy-data-oversight/pay-leave/pay-administration/fact-sheets/federal-employee-compensation-package/"),
]


def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|nav|header|footer).*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"&nbsp;?", " ", text)
    text = re.sub(r"&amp;?", "&", text)
    return re.sub(r"\s+", " ", text).strip()


def load_opm_page(title: str, url: str, html: str) -> RealRecord:
    text = html_to_text(html)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    chunks = [
        make_chunk(
            "opm-hr", f"opm-{slug}-{i}", f"opm-{slug}", title, text[j : j + 1200],
            section=title, metadata={"url": url, "public_domain": True},
        )
        for i, j in enumerate(range(0, max(1, len(text)), 1000))
        if len(text[j : j + 1200]) > 120
    ]
    return RealRecord(
        id=f"opm-{slug}", project="semantic-hr", source="opm-hr", query="",
        chunks=chunks, metadata={"url": url, "title": title},
    )

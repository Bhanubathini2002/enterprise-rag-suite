"""Projects 1-5: Semantic, Hybrid, Graph, Hierarchical, Multimodal RAG."""

from __future__ import annotations

from collections import defaultdict, deque

from .core import (
    Answer,
    BM25Index,
    CaptionVisionFake,
    Chunk,
    LexicalReranker,
    Principal,
    VectorStore,
    grounded_answer,
    lexical_overlap,
    rrf,
)


def C(cid, doc, title, text, **kw):
    return Chunk(id=cid, doc_id=doc, title=title, text=text, **kw)


# ---------------------------------------------------------- 1. Semantic RAG
class SemanticHR:
    """HR policy & benefits: paraphrase-heavy questions, meaning over terms,
    department ACLs (compensation bands are HR-only)."""

    name = "semantic-hr"

    def __init__(self):
        self.store = VectorStore()
        self.store.add_many(
            [
                C(
                    "hr-leave",
                    "hr-handbook",
                    "Annual Leave Policy",
                    "Employees accrue 20 days of annual leave per year, prorated monthly. "
                    "Leave requests need manager approval at least two weeks ahead.",
                    section="Leave",
                ),
                C(
                    "hr-sick",
                    "hr-handbook",
                    "Sick Leave Policy",
                    "Sick leave is 10 days per year. A medical certificate is required after "
                    "three consecutive days of illness absence.",
                    section="Leave",
                ),
                C(
                    "hr-benefits",
                    "benefits-guide",
                    "Health Benefits",
                    "The company pays 80 percent of health insurance premiums including dental "
                    "and vision coverage. Retirement 401k matching is 4 percent of salary.",
                    section="Benefits",
                ),
                C(
                    "hr-remote",
                    "hr-handbook",
                    "Workplace Policy",
                    "Hybrid workplace: staff work from the office three days a week and remote "
                    "two days. Fully remote roles need VP approval.",
                    section="Workplace",
                ),
                C(
                    "hr-comp",
                    "comp-bands",
                    "Compensation Bands (HR only)",
                    "Compensation bands: L5 salary range 140k-180k, bonus target 15 percent. "
                    "Pay equity reviews run every March.",
                    section="Compensation",
                    departments=("hr",),
                ),
                C(
                    "hr-exit",
                    "hr-handbook",
                    "Termination & Offboarding",
                    "Resignation requires four weeks notice. Offboarding includes returning "
                    "the laptop and badge on the final day.",
                    section="Termination",
                ),
            ]
        )

    def ask(self, query: str, p: Principal) -> Answer:
        hits = self.store.search(query, p, k=3)
        return grounded_answer(
            self.name,
            query,
            hits,
            threshold=0.08,
            trace={"retriever": "vector", "acl_departments": list(p.departments)},
        )


# ---------------------------------------------------------- 2. Hybrid RAG
class HybridLegal:
    """Legal contract & compliance clause search: exact clause numbers and
    defined terms (BM25) + meaning (vector), fused with RRF, reranked,
    filtered by jurisdiction / effective date."""

    name = "hybrid-legal"

    def __init__(self):
        docs = [
            C(
                "lg-9-4-2",
                "msa-acme",
                "MSA Clause 9.4.2 Indemnification Cap",
                "Clause 9.4.2: each party's aggregate indemnification liability is capped at "
                "twelve months of fees paid under this Agreement, except for wilful misconduct.",
                section="9.4.2",
                metadata={"jurisdiction": "US-DE", "effective": "2025-01-01", "type": "MSA"},
            ),
            C(
                "lg-9-4-1",
                "msa-acme",
                "MSA Clause 9.4.1 Indemnification",
                "Clause 9.4.1: each party shall indemnify the other against third party claims "
                "arising from negligence or breach of this Agreement.",
                section="9.4.1",
                metadata={"jurisdiction": "US-DE", "effective": "2025-01-01", "type": "MSA"},
            ),
            C(
                "lg-12-1",
                "msa-acme",
                "MSA Clause 12.1 Termination for Convenience",
                "Clause 12.1: either party may terminate for convenience with ninety days "
                "written notice. Termination does not relieve payment obligations accrued.",
                section="12.1",
                metadata={"jurisdiction": "US-DE", "effective": "2025-01-01", "type": "MSA"},
            ),
            C(
                "lg-5-2",
                "dpa-eu",
                "DPA Clause 5.2 Confidentiality & Sub-processors",
                "Clause 5.2: the processor shall keep personal data confidential and engage "
                "sub-processors only with prior written authorisation under GDPR.",
                section="5.2",
                metadata={"jurisdiction": "EU", "effective": "2024-06-01", "type": "DPA"},
            ),
            C(
                "lg-7-3",
                "msa-acme",
                "MSA Clause 7.3 Limitation of Liability",
                "Clause 7.3: neither party is liable for indirect or consequential damages. "
                "Liability for data breach is capped at twenty four months of fees.",
                section="7.3",
                metadata={"jurisdiction": "US-DE", "effective": "2025-01-01", "type": "MSA"},
            ),
            C(
                "lg-3-1",
                "nda",
                "NDA Clause 3.1 Confidential Information",
                "Clause 3.1: Confidential Information means non-public information disclosed "
                "by either party, protected for three years after disclosure.",
                section="3.1",
                metadata={"jurisdiction": "US-CA", "effective": "2023-03-15", "type": "NDA"},
            ),
        ]
        # Semantic distractors: same meaning-space as indemnification, no exact clause id.
        for i in range(6):
            docs.append(
                C(
                    f"lg-distract-{i}",
                    "playbook",
                    f"Negotiation Playbook Note {i}",
                    "Indemnification liability cap fees misconduct claims negligence breach "
                    "agreement party aggregate twelve months discussion guidance fallback position.",
                    section="playbook",
                    metadata={"jurisdiction": "US-DE", "effective": "2025-01-01", "type": "playbook"},
                )
            )
        self.store = VectorStore()
        self.store.add_many(docs)
        self.bm25 = BM25Index()
        self.bm25.add_many(docs)
        self.reranker = LexicalReranker()

    def search(self, query, p, k=5, filters=None, mode="hybrid"):
        if mode == "semantic":
            return self.store.search(query, p, k=k, filters=filters)
        vec = self.store.search(query, p, k=10, filters=filters)
        lex = self.bm25.search(query, p, k=10, filters=filters)
        fused = rrf([vec, lex], k=10)
        return self.reranker.rerank(query, fused, k=k)

    serving_source: str | None = None  # set by real-data serving install

    def ask(self, query: str, p: Principal, filters: dict | None = None) -> Answer:
        hits = self.search(query, p, k=3, filters=filters)
        if self.serving_source and hits:
            # Real corpus + hashing embedder: RRF scores are rank-based and
            # never near zero, so gate on lexical evidence instead — an
            # off-topic query must abstain, not cite a random contract.
            overlap = lexical_overlap(query, hits[0].chunk.title + " " + hits[0].chunk.text)
            if overlap < 2:
                return Answer(
                    self.name, query,
                    "I can't find contract evidence for that in the CUAD sample, so I won't guess.",
                    [], True, 0.1,
                    {"retriever": "bm25+vector+rrf+rerank", "lexical_overlap": overlap,
                     "abstained_reason": "insufficient lexical evidence in real corpus"},
                )
        return grounded_answer(
            self.name,
            query,
            hits,
            threshold=0.01,
            trace={"retriever": "bm25+vector+rrf+rerank", "filters": filters or {}},
        )


# ---------------------------------------------------------- 3. Graph RAG
class GraphAML:
    """AML / fraud investigation: customer-account-device-transaction-merchant
    graph, multi-hop traversal, path evidence for every claim."""

    name = "graph-aml"

    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: dict[str, list[tuple[str, str]]] = defaultdict(list)

        def node(nid, kind, **attrs):
            self.nodes[nid] = {"kind": kind, **attrs}

        def edge(a, rel, b):
            self.edges[a].append((rel, b))
            self.edges[b].append((rel + "_rev", a))

        node("cust:alice", "customer", name="Alice Rahman", risk="medium")
        node("cust:bob", "customer", name="Bob Chen", risk="low")
        node("cust:carol", "customer", name="Carol Diaz", risk="high")
        node("acct:A1", "account", opened="2024-01-10")
        node("acct:B1", "account", opened="2023-05-02")
        node("acct:C1", "account", opened="2025-11-20")
        node("device:D9", "device", fingerprint="fp-9", first_seen="2025-12-01")
        node("device:D2", "device", fingerprint="fp-2", first_seen="2024-02-01")
        node("merch:M7", "merchant", name="QuickCrypto Exchange", category="crypto")
        node("merch:M1", "merchant", name="City Grocer", category="grocery")
        node("txn:T100", "transaction", amount=9500, currency="USD", date="2025-12-20")
        node("txn:T101", "transaction", amount=9800, currency="USD", date="2025-12-21")
        node("txn:T102", "transaction", amount=42, currency="USD", date="2025-12-21")
        edge("cust:alice", "owns", "acct:A1")
        edge("cust:bob", "owns", "acct:B1")
        edge("cust:carol", "owns", "acct:C1")
        edge("cust:alice", "uses_device", "device:D9")
        edge("cust:carol", "uses_device", "device:D9")  # shared device = ring signal
        edge("cust:bob", "uses_device", "device:D2")
        edge("acct:A1", "sent", "txn:T100")
        edge("txn:T100", "to_merchant", "merch:M7")
        edge("acct:C1", "sent", "txn:T101")
        edge("txn:T101", "to_merchant", "merch:M7")
        edge("acct:B1", "sent", "txn:T102")
        edge("txn:T102", "to_merchant", "merch:M1")

    def paths(
        self, start: str, max_hops: int = 4, target_kind: str | None = None
    ) -> list[list[tuple[str, str, str]]]:
        """BFS multi-hop traversal returning explicit (from, rel, to) paths."""
        out, queue = [], deque([(start, [])])
        seen = {start}
        while queue:
            node_id, path = queue.popleft()
            if len(path) >= max_hops:
                continue
            for rel, nxt in self.edges[node_id]:
                if nxt in [s for s, _, _ in path] or nxt == start:
                    continue
                new = path + [(node_id, rel, nxt)]
                if target_kind is None or self.nodes[nxt]["kind"] == target_kind:
                    out.append(new)
                if nxt not in seen or len(new) < 3:
                    seen.add(nxt)
                    queue.append((nxt, new))
        return out

    def shared_device_customers(self, customer: str) -> list[str]:
        devices = [b for rel, b in self.edges[customer] if rel == "uses_device"]
        others = []
        for d in devices:
            for rel, b in self.edges[d]:
                if rel == "uses_device_rev" and b != customer:
                    others.append(b)
        return sorted(set(others))

    def ask(self, query: str, p: Principal) -> Answer:
        q = query.lower()
        cust = next(
            (
                n
                for n, a in self.nodes.items()
                if a["kind"] == "customer" and a["name"].split()[0].lower() in q
            ),
            "cust:alice",
        )
        shared = self.shared_device_customers(cust)
        merch_paths = [pth for pth in self.paths(cust, 4, "merchant")]
        evidence, cites = [], []
        for pth in merch_paths[:3]:
            desc = " -> ".join([pth[0][0]] + [f"[{r}] {b}" for _, r, b in pth])
            evidence.append(f"Path evidence: {desc}.")
            cites.append(
                {
                    "chunk_id": pth[-1][2],
                    "doc_id": "aml-graph",
                    "title": desc,
                    "section": "graph-path",
                    "page": None,
                    "region": "",
                    "modality": "graph",
                    "snippet": desc,
                    "source": "", "license": "", "attribution": "",
                }
            )
        risk = "elevated: shared device with " + ", ".join(shared) if shared else "no shared-device signal"
        answer = f"{self.nodes[cust]['name']} risk is {risk}. " + " ".join(evidence)
        return Answer(
            self.name,
            query,
            answer,
            cites,
            False,
            0.9,
            {"start_node": cust, "shared_device_customers": shared, "merchant_paths": len(merch_paths)},
        )


# ---------------------------------------------------------- 4. Hierarchical RAG
class HierarchicalFilings:
    """10-K / regulatory filing & large-manual Q&A: document -> section ->
    chunk. Summary routing picks sections first, then chunk retrieval inside
    them, then parent-context expansion for the answer."""

    name = "hierarchical-filings"

    def __init__(self):
        # (doc, section, summary, [(chunk_id, text)])
        self.sections = [
            (
                "10k-2025",
                "Risk Factors",
                "risks exposure supply chain cybersecurity regulation competition",
                [
                    (
                        "hf-risk-1",
                        "Supply chain concentration in two vendors creates exposure to "
                        "component shortages that could delay product shipments.",
                    ),
                    (
                        "hf-risk-2",
                        "Cybersecurity incidents could expose customer data and trigger "
                        "regulatory penalties under state privacy laws.",
                    ),
                ],
            ),
            (
                "10k-2025",
                "Financial Results",
                "revenue sales profit earnings growth margin debt liability",
                [
                    (
                        "hf-fin-1",
                        "Revenue grew 18 percent to 4.2 billion dollars driven by "
                        "subscription sales. Gross margin expanded to 71 percent.",
                    ),
                    (
                        "hf-fin-2",
                        "Long term debt liability totals 900 million dollars maturing in "
                        "2028. Operating profit was 610 million dollars.",
                    ),
                ],
            ),
            (
                "10k-2025",
                "Liquidity",
                "cash liquidity capital expenditure borrowing credit facility",
                [
                    (
                        "hf-liq-1",
                        "Cash and equivalents were 1.1 billion dollars. The revolving "
                        "credit facility of 500 million dollars was undrawn at year end.",
                    )
                ],
            ),
            (
                "manual-v9",
                "Maintenance",
                "maintenance service interval torque calibration replacement schedule",
                [
                    (
                        "hf-maint-1",
                        "Calibrate the torque sensor every 6 months. Replace hydraulic "
                        "filters at 2000 operating hours per the maintenance schedule.",
                    )
                ],
            ),
        ]
        self.summary_store = VectorStore()
        self.summary_store.add_many(
            [
                C(
                    f"sum-{i}",
                    doc,
                    f"{doc} :: {sec}",
                    summary,
                    section=sec,
                    metadata={"section_key": f"{doc}|{sec}"},
                )
                for i, (doc, sec, summary, _) in enumerate(self.sections)
            ]
        )
        self.chunk_store = VectorStore()
        self.parent: dict[str, tuple[str, str]] = {}
        for doc, sec, summary, chunks in self.sections:
            for cid, text in chunks:
                self.chunk_store.add(
                    C(cid, doc, f"{doc} {sec}", text, section=sec, metadata={"section_key": f"{doc}|{sec}"})
                )
                self.parent[cid] = (doc, sec)

    def route(self, query: str, p: Principal, top_sections: int = 2) -> list[str]:
        hits = self.summary_store.search(query, p, k=top_sections)
        return [h.chunk.metadata["section_key"] for h in hits]

    def ask(self, query: str, p: Principal) -> Answer:
        routed = self.route(query, p)
        hits = [
            h for h in self.chunk_store.search(query, p, k=8) if h.chunk.metadata["section_key"] in routed
        ][:3]
        ans = grounded_answer(
            self.name,
            query,
            hits,
            threshold=0.05,
            trace={"routed_sections": routed, "expansion": "parent-section"},
        )
        if not ans.abstained:
            doc, sec = self.parent[hits[0].chunk.id]
            siblings = [
                t
                for d, s, _, ch in self.sections
                if (d, s) == (doc, sec)
                for cid, t in ch
                if cid != hits[0].chunk.id
            ]
            ans.trace["parent_context"] = {"doc": doc, "section": sec, "siblings": siblings}
            if siblings:
                ans.answer += f" (Section context, {sec}: {siblings[0]})"
        return ans


# ---------------------------------------------------------- 5. Multimodal RAG
class MultimodalClaims:
    """Insurance claims evidence: text + tables + image/diagram captions,
    page/region citations. Vision/OCR are provider interfaces; the local
    fake returns stored captions and never claims to have read pixels."""

    name = "multimodal-claims"

    def __init__(self, vision=None):
        self.vision = vision or CaptionVisionFake()
        assets = [
            {
                "id": "mm-text-1",
                "modality": "text",
                "page": 1,
                "region": "para-2",
                "text": "Claim CLM-1042: policyholder reports water damage from a burst pipe "
                "in the kitchen on 12 December. Flooring and cabinets affected.",
            },
            {
                "id": "mm-table-1",
                "modality": "table",
                "page": 2,
                "region": "table:estimates row:flooring",
                "text": "Repair estimate table: flooring replacement 4200 USD, cabinet repair "
                "2600 USD, plumbing emergency callout 450 USD, total 7250 USD.",
            },
            {
                "id": "mm-img-1",
                "modality": "image",
                "page": 3,
                "region": "bbox:120,80,640,520",
                "caption": "Photo of kitchen showing warped laminate flooring and water stain "
                "under the sink cabinet, consistent with pipe leak damage.",
            },
            {
                "id": "mm-diagram-1",
                "modality": "diagram",
                "page": 4,
                "region": "bbox:40,40,900,700",
                "caption": "Floor plan diagram marking kitchen (affected), hallway (minor "
                "moisture), bedrooms (unaffected). Shutoff valve location annotated.",
            },
            {
                "id": "mm-text-2",
                "modality": "text",
                "page": 1,
                "region": "para-5",
                "text": "Claim CLM-2099: vehicle collision damage to front bumper and headlamp. "
                "No injuries reported. Police report attached.",
            },
        ]
        self.store = VectorStore()
        for a in assets:
            text = a.get("text") or self.vision.caption(a)
            self.store.add(
                C(
                    a["id"],
                    "claim-file",
                    f"Claim evidence {a['id']}",
                    text,
                    page=a["page"],
                    region=a["region"],
                    modality=a["modality"],
                    metadata={"claim": "CLM-1042" if a["id"] != "mm-text-2" else "CLM-2099"},
                )
            )

    def ask(self, query: str, p: Principal, filters: dict | None = None) -> Answer:
        hits = self.store.search(query, p, k=4, filters=filters)
        ans = grounded_answer(
            self.name,
            query,
            hits,
            threshold=0.05,
            trace={
                "modalities": sorted({h.chunk.modality for h in hits}),
                "vision_provider": type(self.vision).__name__,
            },
        )
        return ans

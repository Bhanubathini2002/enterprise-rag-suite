#!/usr/bin/env python3
"""Real-data evals over fetched cache (separate from synthetic golden eval).

Retrieval: for each record with a query + relevant chunk ids, rank the union
of that dataset's chunks with the suite's deterministic vector store (and
BM25+RRF for CUAD hybrid) and report Recall@3 / MRR. These numbers measure
the local hashing embedder on real text — expect far below a production
embedding model; that gap is the point of reporting them separately.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragsuite.core import BM25Index, Principal, VectorStore, rrf  # noqa: E402
from ragsuite.datasets import derive_adaptive, derive_raft, records_from_jsonl  # noqa: E402
from ragsuite.evalharness import mrr, recall_at_k  # noqa: E402


def cache_dir() -> Path:
    return Path(os.environ.get("RAGSUITE_DATA_DIR", Path.home() / ".cache/enterprise-rag-suite/datasets"))


def eval_records(name: str, records, hybrid: bool = False, max_queries: int = 300) -> dict:
    chunks, seen = [], set()
    corpus_file = cache_dir() / f"{name}-corpus.jsonl"
    if corpus_file.exists():
        from ragsuite.core import Chunk

        for line in corpus_file.read_text().splitlines():
            d = json.loads(line)
            chunks.append(Chunk(id=d["id"], doc_id=d["id"], title=d["title"], text=d["text"]))
            seen.add(d["id"])
    for r in records:
        for c in r.chunks:
            if c.id not in seen:
                seen.add(c.id)
                chunks.append(c)
    store, bm25 = VectorStore(), BM25Index()
    store.add_many(chunks)
    bm25.add_many(chunks)
    p = Principal(departments=("all-staff", "hr", "legal", "clinical", "support"))
    cases = [r for r in records if r.query and r.relevant_chunk_ids][:max_queries]
    recalls, mrrs = [], []
    for r in cases:
        if hybrid:
            ranked = [h.chunk.id for h in rrf([store.search(r.query, p, k=10), bm25.search(r.query, p, k=10)], k=10)]
        else:
            ranked = [h.chunk.id for h in store.search(r.query, p, k=10)]
        rel = set(r.relevant_chunk_ids)
        recalls.append(recall_at_k(ranked, rel, 3))
        mrrs.append(mrr(ranked, rel))
    n = max(1, len(cases))
    return {
        "dataset": name,
        "records": len(records),
        "chunks_indexed": len(chunks),
        "queries_evaluated": len(cases),
        "recall@3": round(sum(recalls) / n, 4),
        "mrr": round(sum(mrrs) / n, 4),
        "retriever": "bm25+vector+rrf" if hybrid else "vector(hashing-embedder)",
        "labels": dict(Counter(r.label for r in records if r.label)),
    }


def main() -> int:
    results, all_records = [], []
    for path in sorted(cache_dir().glob("*.jsonl")):
        if path.name.endswith("-corpus.jsonl"):
            continue
        records = records_from_jsonl(path.read_text())
        all_records.extend(records)
        if any(r.query and r.relevant_chunk_ids for r in records):
            results.append(eval_records(path.stem, records, hybrid=(path.stem == "cuad")))
        else:
            results.append(
                {
                    "dataset": path.stem,
                    "records": len(records),
                    "chunks_indexed": sum(len(r.chunks) for r in records),
                    "queries_evaluated": 0,
                    "note": "corpus-only (no labeled queries); sections: "
                    + str(records[0].metadata.get("sections", [])[:8]) if records else "",
                }
            )
    derived = {
        "adaptive_tiers": dict(Counter(d["tier"] for d in derive_adaptive(all_records))),
        "raft_examples_from_cuad_financebench": len(
            derive_raft([r for r in all_records if r.source in ("cuad", "financebench")])
        ),
    }
    print(json.dumps({"real_data_eval": results, "derived": derived}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

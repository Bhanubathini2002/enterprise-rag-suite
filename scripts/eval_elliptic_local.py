#!/usr/bin/env python3
"""Local-only Elliptic graph eval (CC BY-NC-ND 4.0 — never commit/serve data).

Reads the user-downloaded Kaggle CSVs from the dataset cache outside git
(``~/.cache/enterprise-rag-suite/datasets/elliptic/`` or ``$RAGSUITE_DATA_DIR``)
and prints aggregate counts/metrics only — no node ids, no data rows.
"""

from __future__ import annotations

import json
import os
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragsuite.datasets import elliptic_local_eval, load_elliptic_local  # noqa: E402


def main() -> int:
    cache = Path(
        os.environ.get("RAGSUITE_DATA_DIR", Path.home() / ".cache/enterprise-rag-suite/datasets")
    )
    folder = cache / "elliptic"
    classes, edgelist = folder / "elliptic_txs_classes.csv", folder / "elliptic_txs_edgelist.csv"
    if not classes.exists() or not edgelist.exists():
        print(
            "Elliptic CSVs not in local cache. Download elliptic_txs_classes.csv and "
            "elliptic_txs_edgelist.csv under your own Kaggle account and place them in "
            f"{folder} (see docs/DATASETS.md).",
            file=sys.stderr,
        )
        return 2
    start = time.perf_counter()
    graph = load_elliptic_local(classes, edgelist, limit=None)
    load_s = time.perf_counter() - start
    result = elliptic_local_eval(graph)
    result["load_seconds"] = round(load_s, 3)
    result["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

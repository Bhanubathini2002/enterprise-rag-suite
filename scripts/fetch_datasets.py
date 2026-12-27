#!/usr/bin/env python3
"""Fetch real public datasets into a cache OUTSIDE git (opt-in, no login).

Usage:
  python scripts/fetch_datasets.py list
  python scripts/fetch_datasets.py fetch cuad financebench pubmedqa --limit 100
  SEC_USER_AGENT="Your Name you@example.com" python scripts/fetch_datasets.py fetch edgar
  python scripts/fetch_datasets.py fetch elliptic   # login-gated: prints instructions

Cache: $RAGSUITE_DATA_DIR or ~/.cache/enterprise-rag-suite/datasets
Each fetch writes <id>.jsonl (normalized RealRecords) + manifest.json entries
with source, license, accessed date, record count and SHA-256 of the JSONL.
Login-gated sources (Elliptic, IBM AML on Kaggle) are never fetched here and
no credentials are accepted — download under your own account, then use the
local loaders in ragsuite.datasets.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragsuite.datasets import (  # noqa: E402
    ACCESSED,
    OPM_PAGES,
    REGISTRY,
    load_chartqa,
    load_cuad,
    load_edgar_filing,
    load_financebench,
    load_multiwoz,
    load_opm_page,
    load_pubmedqa,
    load_scifact,
    load_support_tickets,
    parse_qrels_tsv,
    records_to_jsonl,
    sha256_bytes,
)

UA = "enterprise-rag-suite/1.0 (dataset fetch; contact via GitHub repo)"


def cache_dir() -> Path:
    d = Path(os.environ.get("RAGSUITE_DATA_DIR", Path.home() / ".cache/enterprise-rag-suite/datasets"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def http_get(url: str, ua: str = UA, timeout: int = 60, extra_headers: dict | None = None) -> bytes:
    headers = {"User-Agent": ua, "Accept-Encoding": "gzip, deflate", **(extra_headers or {})}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            import gzip

            data = gzip.decompress(data)
        return data


def hf_rows(dataset: str, config: str, split: str, limit: int) -> list[dict]:
    rows: list[dict] = []
    while len(rows) < limit:
        n = min(100, limit - len(rows))
        url = "https://datasets-server.huggingface.co/rows?" + urllib.parse.urlencode(
            {"dataset": dataset, "config": config, "split": split, "offset": len(rows), "length": n}
        )
        data = json.loads(http_get(url))
        batch = [r["row"] for r in data.get("rows", [])]
        if not batch:
            break
        rows.extend(batch)
        time.sleep(0.2)  # be polite to the datasets server
    return rows


def fetch_scifact(limit: int):
    corpus = hf_rows("BeIR/scifact", "corpus", "corpus", 100000)  # full 5,183 for valid qrels eval
    queries = hf_rows("BeIR/scifact", "queries", "queries", 100000)
    qrels = parse_qrels_tsv(
        http_get("https://huggingface.co/datasets/BeIR/scifact-qrels/resolve/main/test.tsv").decode()
    )
    records = load_scifact(corpus, queries, qrels)
    # Full corpus indexed once by eval (records carry only relevant chunks).
    corpus_path = cache_dir() / "scifact-corpus.jsonl"
    with open(corpus_path, "w") as f:
        for r in corpus:
            f.write(json.dumps({"id": f"scifact-{r['_id']}", "title": r.get("title", ""), "text": r.get("text", "")}) + "\n")
    print(f"scifact corpus: {len(corpus)} docs -> {corpus_path}")
    return records[:limit] if limit else records


def fetch_cuad(limit: int):
    raw = cache_dir() / "CUAD_v1.json"
    if not raw.exists():
        print("downloading CUAD_v1.json (~40 MB, CC BY 4.0)…")
        raw.write_bytes(
            http_get("https://huggingface.co/datasets/theatticusproject/cuad/resolve/main/CUAD_v1/CUAD_v1.json", timeout=300)
        )
    data = json.loads(raw.read_text())
    return load_cuad(data, max_contracts=max(1, limit // 8) if limit else 20)


def fetch_edgar(limit: int):
    ua = os.environ.get("SEC_USER_AGENT", "")
    if "@" not in ua:
        raise SystemExit("Set SEC_USER_AGENT='Your Name you@example.com' (SEC fair access; contact, not a credential)")
    cik = os.environ.get("SEC_CIK", "0000320193")  # default Apple; override per company
    try:
        subs = json.loads(http_get(f"https://data.sec.gov/submissions/CIK{cik}.json", ua=ua, extra_headers={"Host": "data.sec.gov"}))
    except Exception as e:
        raise SystemExit(f"EDGAR fetch failed ({e}). SEC requires a declared User-Agent with a real contact email; set SEC_USER_AGENT='Your Name you@example.com'.") from e
    time.sleep(0.2)
    recent = subs["filings"]["recent"]
    for form, accession, doc, date in zip(
        recent["form"], recent["accessionNumber"], recent["primaryDocument"], recent["filingDate"], strict=False
    ):
        if form == "10-K":
            acc = accession.replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{doc}"
            text = http_get(url, ua=ua, timeout=120, extra_headers={"Host": "www.sec.gov"}).decode("utf-8", "ignore")
            print(f"EDGAR {subs.get('name')} 10-K {date} accession {accession} bytes {len(text)}")
            return load_edgar_filing(text[:2_000_000], company=subs.get("name", cik), accession=accession)
    raise SystemExit("No 10-K found in recent filings for CIK " + cik)


def fetch_opm(limit: int):
    records = []
    for title, url in OPM_PAGES:
        try:
            html = http_get(url, timeout=60).decode("utf-8", "ignore")
        except Exception as e:
            print(f"opm-hr: SKIP {title} ({e})")
            continue
        rec = load_opm_page(title, url, html)
        print(f"opm-hr: {title}: {len(rec.chunks)} chunks")
        records.append(rec)
        time.sleep(0.5)
    return records


FETCHERS = {
    "opm-hr": fetch_opm,
    "scifact": fetch_scifact,
    "cuad": fetch_cuad,
    "financebench": lambda limit: load_financebench(hf_rows("PatronusAI/financebench", "default", "train", limit or 150)),
    "pubmedqa": lambda limit: load_pubmedqa(hf_rows("qiaojin/PubMedQA", "pqa_labeled", "train", limit or 200)),
    "chartqa": lambda limit: load_chartqa(hf_rows("HuggingFaceM4/ChartQA", "default", "val", limit or 100)),
    "support-tickets": lambda limit: load_support_tickets(
        hf_rows("Tobi-Bueck/customer-support-tickets", "default", "train", (limit or 100) * 5)
    )[: limit or 100],
    "multiwoz": lambda limit: load_multiwoz(
        json.loads(
            http_get("https://github.com/budzianowski/multiwoz/raw/master/data/MultiWOZ_2.2/dev/dialogues_001.json")
        )
    )[: limit or 100],
    "edgar": fetch_edgar,
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["list", "fetch"])
    ap.add_argument("ids", nargs="*", help="dataset ids (see list)")
    ap.add_argument("--limit", type=int, default=0, help="max records per dataset (0 = fetcher default)")
    args = ap.parse_args()

    if args.command == "list":
        for s in REGISTRY.values():
            gate = f"LOGIN: {s.login_detail}" if s.login_required else "no login"
            print(f"{s.id:18} {s.project:24} {gate:60} {s.license[:80]}")
        return 0

    manifest_path = cache_dir() / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for ds_id in args.ids:
        src = REGISTRY.get(ds_id)
        if src is None:
            print(f"unknown dataset {ds_id!r}; run list", file=sys.stderr)
            return 2
        if src.login_required or ds_id not in FETCHERS:
            print(f"{ds_id}: LOGIN-GATED / loader-only. {src.login_detail}\n  {src.url}\n  License: {src.license}")
            continue
        records = FETCHERS[ds_id](args.limit)
        payload = records_to_jsonl(records).encode()
        out = cache_dir() / f"{ds_id}.jsonl"
        out.write_bytes(payload)
        manifest[ds_id] = {
            "source": src.url,
            "license": src.license,
            "attribution": src.attribution,
            "revision": src.revision,
            "accessed": ACCESSED,
            "records": len(records),
            "chunks": len({c.id for r in records for c in r.chunks}),
            "sha256": sha256_bytes(payload),
            "file": str(out),
        }
        print(f"{ds_id}: {len(records)} records -> {out} sha256={manifest[ds_id]['sha256'][:16]}…")
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

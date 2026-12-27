# Real public datasets — provenance, licenses, login gates

Verified 2026-12-27 against publisher/Hugging Face cards and official pages.
**No dataset rows are committed to git.** Fetch scripts cache outside the repo
(`$RAGSUITE_DATA_DIR` or `~/.cache/enterprise-rag-suite/datasets`) and write a
manifest with source, license, revision, access date, record count and SHA-256.
Local/tests default to the synthetic seed (offline); the demo deployment
enables real-data serving for the four public-license sources (matrix below). Machine-readable registry for the UI: `configs/datasets.json`
(per-project dataset name, source URL, license, fetched record/chunk counts,
sample questions answerable from the loaded records).

```bash
python scripts/fetch_datasets.py list
python scripts/fetch_datasets.py fetch opm-hr cuad financebench pubmedqa chartqa support-tickets multiwoz scifact
SEC_USER_AGENT="Your Name you@example.com" python scripts/fetch_datasets.py fetch edgar
python scripts/eval_datasets.py   # real-data eval, reported separately from synthetic
python scripts/eval_elliptic_local.py  # local-only Elliptic aggregate eval (NC-ND)
```

## Per-project mapping

| Project | Real source | License (verified) | Login | Commercial use |
|---|---|---|---|---|
| semantic-hr | **U.S. OPM federal HR policy & benefits pages** (leave, FEHB, FERS, holidays, paid parental leave) + BEIR SciFact as separate retrieval benchmark | OPM: U.S. Government work, public domain (17 U.S.C. §105; contractor/third-party embedded material excluded). SciFact: HF card CC BY-SA 4.0 but BEIR paper lists CC BY-NC 2.0 — conflict, treat as non-commercial | No | OPM yes; SciFact caution/no |
| hybrid-legal | CUAD v1 (510 contracts, 13k+ expert clause labels, 41 categories) | CC BY 4.0, attribution to The Atticus Project; underlying contracts are public SEC filings, no warranty on their status | No | Yes |
| graph-aml | Elliptic Bitcoin graph; IBM AMLworld transactions | Elliptic CC BY-NC-ND 4.0. IBM data CDLA-Sharing-1.0 (repo code Apache-2.0) | **Yes — Kaggle account** (see below) | Elliptic no; IBM caution |
| hierarchical-filings | SEC EDGAR 10-K (primary) + FinanceBench open sample (150 QA) | EDGAR public filings under SEC fair access. FinanceBench CC BY-NC 4.0 | No (EDGAR needs declared contact User-Agent) | EDGAR caution; FinanceBench **no** |
| multimodal-claims | ChartQA chart-image QA sample | GPL-3.0 per HF card | No | Caution |
| agentic-servicedesk | Customer Support Tickets, Incident/Technical subset | CC BY-NC 4.0 | No | **No** |
| corrective-support | MultiWOZ 2.2 dialogues | Apache-2.0 per HF card (repo code MIT) | No | Yes |
| selfrag-clinical | PubMedQA pqa_labeled (1,000 expert yes/no/maybe) | MIT dataset; abstracts retain publisher rights | No | Caution |
| adaptive-router | Complexity tiers derived from the real queries above | Inherits source licenses; labels are heuristic, not human gold | No | Caution |
| raft-underwriting | Oracle/distractor sets derived from CUAD / FinanceBench QA | CUAD-derived CC BY 4.0; FinanceBench-derived CC BY-NC 4.0 eval-only | No | Caution |

## Serving matrix (what actually answers)

`REAL_DATA_SERVING=1` (demo compose default) fetches/loads the four
public-license sources in a background thread at startup into the cache
volume (`RAGSUITE_DATA_DIR`, demo: named volume `rag-datasets` at
`/data/datasets`), verifies manifest SHA-256 before serving from cache, and
falls back to the synthetic seed per project on any failure. Badges, sample
questions and `trace.serving` reflect the actual state (`real` / `loading` /
`fallback` / `synthetic`) from `GET /ready` / `GET /projects/{id}` — never
static text. NC/GPL/NC-ND sources have no serving fetcher code path; they
load only with explicit `REAL_DATA_LOCAL_ONLY=1` plus a pre-fetched local
cache (local/research use, never public serving, never committed).

| Project | Serving corpus | License | Notes |
|---|---|---|---|
| semantic-hr | **Real: U.S. OPM federal HR pages** (8 pages, ~124 chunks) | Public domain (17 U.S.C. §105) | Federal-employee policy, labeled as such; not a private handbook |
| hybrid-legal | **Real: CUAD v1 sample** (20 contracts, 146 QA, expert-labeled clause windows indexed) | CC BY 4.0, attribution in badge + citations | `REAL_DATA_CUAD_CONTRACTS` tunes sample; CUAD_v1.json ~40 MB cached once |
| graph-aml | Synthetic seed | Elliptic CC BY-NC-ND 4.0 (Kaggle login) | Real graph is local/research eval only |
| hierarchical-filings | Synthetic seed | FinanceBench CC BY-NC 4.0; EDGAR pending declared SEC contact | Eval-only until EDGAR contact provided |
| multimodal-claims | Synthetic seed | ChartQA GPL-3.0 | Not served publicly; images never redistributed |
| agentic-servicedesk | Synthetic seed | Support tickets CC BY-NC 4.0, provenance undocumented | Not served publicly |
| corrective-support | **Real: MultiWOZ 2.2 dialogues** (100) | Apache-2.0 | CRAG grade/rewrite preserved; approved-fallback empty in real mode so weak evidence abstains |
| selfrag-clinical | **Real: PubMedQA pqa_labeled sample** (100 QA, ~330 chunks) | MIT dataset; abstracts retain publisher rights | Research QA only — not clinical advice (disclaimer in badge/answers) |
| adaptive-router | Synthetic seed | Derived labels inherit mixed licenses | Router mechanism demo |
| raft-underwriting | Synthetic seed (base RAG) | Derived sets are training/eval artifacts | No model trained; trace says so |

## HR dataset — honest finding

No redistributable private-sector HR policy/benefits dataset with clear
provenance and license was found. Hugging Face HR QA sets exist (e.g.
`Rahil2212/hr-policies-qa-dataset`, `abhishekdey/hr_assistant_qna_dataset`,
both MIT-tagged) but they are company-specific, provenance-unverified, and
read as generated — not used. The closest lawful real corpus is **OPM federal
HR policy/benefits guidance** (public domain), fetched page-by-page with
attribution. It is federal-employee policy, not a private company handbook;
the UI must label it that way. SciFact remains a clearly-separated semantic
retrieval benchmark, not HR data.

## Login-gated sources (user provides access via secure entry, never chat passwords)

| Source | Exact login needed | What to download | Then |
|---|---|---|---|
| Elliptic | Free Kaggle account + accept dataset terms at kaggle.com/datasets/ellipticco/elliptic-data-set | `elliptic_txs_classes.csv`, `elliptic_txs_edgelist.csv` (features optional, ~690 MB) | Downloaded by user 2026-12-27 into local cache only; verified 203,769 nodes / 234,355 edges. `scripts/eval_elliptic_local.py` (aggregate metrics only) |
| IBM AMLworld | Free Kaggle account at kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml | e.g. `HI-Small_Trans.csv` (~5M rows; sample locally) | `ragsuite.datasets.load_ibm_aml_local(csv)` |
| SEC EDGAR | No account; SEC fair access requires a declared User-Agent with a real contact email | — | `SEC_USER_AGENT="Your Name you@example.com"` env for the fetch script |

Warnings that matter:

- **Elliptic HF mirrors tagged MIT are mislabeled.** The Kaggle card license is
  CC BY-NC-ND 4.0: non-commercial, no derivatives, no redistribution.
- **Non-commercial sets** (FinanceBench, support tickets, Elliptic, possibly
  SciFact) must not train commercial models, be committed, or be served as a
  commercial product corpus. They are opt-in eval/research data here.
- **ChartQA is GPL-3.0** and images are not redistributed; the loader keeps
  query/label/modality metadata only. RVL-CDIP was rejected (license "other",
  ~38 GB). No insurance-claims public set with a clear license was found.
- **PubMedQA is research QA, not clinical advice.** Keep the disclaimer.
- **Support-ticket provenance** is not fully documented on its card; report it
  as a public corpus, not verified real tickets. Ticket/contract text is
  PII-redacted in loaders (email/phone/SSN/card patterns) and treated as
  untrusted retrieved content.
- **IBM AMLworld is synthetic** (realistic simulation, no real people) — label
  it synthetic in any report, unlike Elliptic's real (anonymized) graph.

## Attribution

CUAD © The Atticus Project (CC BY 4.0) · FinanceBench © Patronus AI et al.
(CC BY-NC 4.0) · PubMedQA © Jin et al. 2019 (MIT) · MultiWOZ © Budzianowski
et al. / Zang et al. (Apache-2.0) · ChartQA © Masry et al. (GPL-3.0) ·
SciFact © Wadden et al., BEIR © Thakur et al. · OPM/U.S. Government (public
domain) · SEC EDGAR filings (cite company + accession) · Elliptic © Elliptic /
Weber et al. (CC BY-NC-ND 4.0) · IBM AMLworld © Altman et al./IBM
(CDLA-Sharing-1.0) · Support tickets © Tobi-Bueck (CC BY-NC 4.0).

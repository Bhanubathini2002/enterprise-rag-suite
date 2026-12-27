"""Product UI: landing tracks + one chatbot page per project.

Neutral, professional, no external assets (CSP-compatible, works offline).
All dynamic text is rendered with textContent/createElement in the browser
and html.escape on the server — model/dataset text is never injected as HTML.

Dataset badge: read from a structured dataset registry when present
(`docs/datasets.json` or `ragsuite.datasets_registry.DATASETS`, shape:
{project_id: {name, license, url, count}} — landed by the real-datasets PR);
until then it honestly falls back to "synthetic seed".
"""

from __future__ import annotations

import html
import json
import os
from functools import lru_cache
from pathlib import Path

PROJECT_INFO = [
    {
        "id": "semantic-hr",
        "technique": "Semantic RAG",
        "use_case": "HR policy & benefits assistant",
        "problem": "Employees ask HR questions in their own words, and keyword search misses the right policy.",
        "how": "Embeds policies and questions by meaning, retrieves the closest passages, answers with citations.",
        "why": "Semantic search handles paraphrases; department ACLs keep compensation bands HR-only.",
        "questions": [
            "how much time off can I take each year",
            "what happens if I am sick for a week",
            "does the company help pay for health insurance and retirement",
        ],
    },
    {
        "id": "hybrid-legal",
        "technique": "Hybrid RAG",
        "use_case": "Legal contract & compliance clause search",
        "problem": "Lawyers need exact clauses (e.g. 9.4.2) and defined terms that meaning-only search ranks poorly.",
        "how": "Combines BM25 keyword + vector search, merges with RRF, then reranks the top clauses.",
        "why": "Hybrid retrieval gets both exact legal terms and intent \u2014 neither alone is reliable in contracts.",
        "questions": [
            "Clause 9.4.2 indemnification cap",
            "what are the confidentiality obligations",
            "when can either party terminate the agreement",
        ],
    },
    {
        "id": "graph-aml",
        "technique": "Graph RAG",
        "use_case": "AML / fraud investigation",
        "problem": "Fraud hides in connections between accounts, devices and merchants, not in single documents.",
        "how": "Builds an entity graph and traverses multi-hop links, returning the path as auditable evidence.",
        "why": "Graph RAG surfaces fraud rings that document search cannot see.",
        "questions": [
            "investigate Alice for fraud links",
            "who shares a device with Alice",
            "trace Carol to merchants she paid",
        ],
    },
    {
        "id": "hierarchical-filings",
        "technique": "Hierarchical RAG",
        "use_case": "10-K / regulatory filing & manual Q&A",
        "problem": "10-Ks and manuals are hundreds of pages; flat chunk search loses section context.",
        "how": "Routes the question to the right document section first, then expands to parent context.",
        "why": "Hierarchy keeps answers grounded in the correct part of huge structured filings.",
        "questions": [
            "how much did revenue grow and what is gross margin",
            "what are the main risk factors",
            "what did management say about liquidity",
        ],
    },
    {
        "id": "multimodal-claims",
        "technique": "Multimodal RAG",
        "use_case": "Insurance claims evidence",
        "problem": "Claims evidence is photos, tables and diagrams \u2014 text-only RAG ignores most of it.",
        "how": "Indexes text, tables and images together; citations point to page and region.",
        "why": "Adjusters can verify exactly which photo or table cell an answer came from.",
        "questions": [
            "what damage does the kitchen photo show",
            "what is the total claimed amount in the table",
            "where is the water damage located in the diagram",
        ],
    },
    {
        "id": "agentic-servicedesk",
        "technique": "Agentic RAG",
        "use_case": "IT service desk / incident resolution",
        "problem": "Resolving an incident needs live ticket/CMDB data and runbooks, not just document lookup.",
        "how": "A planner calls ticket, CMDB and runbook tools within a step budget, verifies, escalates if unsure.",
        "why": "Agentic RAG completes multi-step resolution while keeping a human escalation path.",
        "questions": [
            "resolve INC-501 VPN login fails",
            "my laptop will not boot, what should I do",
            "check the status of INC-502",
        ],
    },
    {
        "id": "corrective-support",
        "technique": "Corrective RAG (CRAG)",
        "use_case": "Regulated customer support",
        "problem": "In regulated support, a wrong-but-confident answer is a compliance incident.",
        "how": "Grades its own retrieval (correct/ambiguous/incorrect), rewrites, falls back to approved sources, or abstains.",
        "why": "CRAG trades coverage for correctness \u2014 exactly what regulated answers require.",
        "questions": [
            "can I cancel my regulated credit agreement in the cooling-off period",
            "how do I complain about a charge",
            "what is the weather on Mars",
        ],
    },
    {
        "id": "selfrag-clinical",
        "technique": "Self-RAG",
        "use_case": "Pharma / clinical-protocol assistant",
        "problem": "Clinical protocol answers must be right or not given at all.",
        "how": "Reflection loop decides retrieve-or-not, then checks relevance, support and utility before answering.",
        "why": "Self-critique with cite-or-abstain suits high-stakes, evidence-bound domains.",
        "questions": [
            "what dose of study medication do participants receive",
            "who is eligible to join the study",
            "hello, how are you",
        ],
    },
    {
        "id": "adaptive-router",
        "technique": "Adaptive RAG",
        "use_case": "Global employee assistant router",
        "problem": "Sending every employee question to a full agent is slow and expensive; simple ones need less.",
        "how": "Classifies complexity and routes direct / single-retrieval / multi-hop under a cost-latency policy.",
        "why": "Adaptive routing spends compute only where the question earns it, with rationale logged.",
        "questions": [
            "investigate and resolve INC-501 and compare with INC-502",
            "how much annual leave do I get",
            "resolve INC-501 VPN login fails",
        ],
    },
    {
        "id": "raft-underwriting",
        "technique": "RAFT (advanced)",
        "use_case": "Insurance underwriting domain adaptation",
        "problem": "Generic models get distracted by irrelevant policy text and cite the wrong document.",
        "how": "Builds oracle+distractor training sets with cited reasoning, LoRA config and eval vs base RAG.",
        "why": "RAFT teaches domain models to ignore distractors \u2014 pipeline ready, training needs a GPU.",
        "questions": [
            "smoker loading tobacco underwriting",
            "how are pre-existing conditions handled",
            "what loading applies to hazardous occupations",
        ],
    },
]

PROJECT_CARDS = [
    (p["id"], p["technique"], p["use_case"], p["why"], p["questions"][0]) for p in PROJECT_INFO
]
INFO_BY_ID = {p["id"]: p for p in PROJECT_INFO}

_SYNTHETIC = {
    "name": "Synthetic seed data",
    "license": "MIT (this repo)",
    "url": "",
    "count": None,
    "kind": "synthetic",
}


@lru_cache(maxsize=1)
def _dataset_registry() -> dict:
    """Structured registry from the real-datasets PR, if it has landed."""
    try:
        from . import datasets_registry  # type: ignore

        data = getattr(datasets_registry, "DATASETS", None)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    root = Path(__file__).resolve().parents[2]
    # In the Docker image the package is pip-installed into site-packages,
    # so parents[2] is not the app root; configs/ lives at /app/configs
    # (WORKDIR). Search cwd and /app too, plus an explicit env override.
    env_path = os.environ.get("RAG_DATASETS_REGISTRY", "")
    candidates = [Path(env_path)] if env_path else []
    for base in (root, Path.cwd(), Path("/app")):
        candidates += [
            base / "configs" / "datasets.json",
            base / "docs" / "datasets.json",
            base / "datasets.json",
        ]
    for candidate in candidates:
        try:
            if candidate.is_file():
                data = json.loads(candidate.read_text())
                if isinstance(data, dict):
                    # Merged registry shape: {"projects": {id: {...}}, ...}
                    projects = data.get("projects")
                    return projects if isinstance(projects, dict) else data
        except Exception:
            continue
    return {}


def dataset_info(project_id: str, serving: dict | None = None) -> dict:
    """Badge data reflecting ACTUAL serving state (from ragsuite.serving),
    never static registry text alone.

    - state "real": answering from the named public dataset right now.
    - state "loading"/"fallback": synthetic seed is serving; say so.
    - synthetic-only projects (NC/GPL/NC-ND or derived): synthetic seed,
      with the real dataset named only as local/eval-only, never implied
      to be serving or commercially cleared.
    """
    from .serving import POLICIES

    entry = _dataset_registry().get(project_id)
    policy = POLICIES.get(project_id)
    state = (serving or {}).get("state", "synthetic")
    base = {
        "name": "Synthetic seed data", "license": "MIT (this repo)", "url": "",
        "count": None, "chunks": None, "commercial_use": "yes",
        "login_required": False, "attribution": "", "kind": "synthetic",
        "serving": state, "disclaimer": policy.disclaimer if policy else "",
    }
    if not (isinstance(entry, dict) and (entry.get("dataset_name") or entry.get("name"))):
        base["mode"] = "answering from synthetic seed data"
        return base
    real = {
        "name": str(entry.get("dataset_name") or entry["name"]),
        "license": str(entry.get("license", "")),
        "url": str(entry.get("source_url") or entry.get("url", "")),
        "commercial_use": str(entry.get("commercial_use", "")),
        "login_required": bool(entry.get("login_required", False)),
        "attribution": str(entry.get("attribution", "")),
    }
    if state == "real":
        return {
            **base, **real, "kind": "real",
            "count": (serving or {}).get("records"),
            "chunks": (serving or {}).get("chunks"),
            "mode": f"answering from {real['name']}",
        }
    if policy is not None and policy.public:
        why = "loading real dataset" if state == "loading" else "real-data load failed, synthetic fallback"
        return {**base, "mode": f"answering from synthetic seed data ({why})",
                "real_dataset": real["name"]}
    return {
        **base,
        "mode": "answering from synthetic seed data "
                f"(real dataset {real['name']} is local/eval-only under its license, not served)",
        "real_dataset": real["name"],
    }


def sample_questions(project_id: str, serving: dict | None = None) -> list[str]:
    """Real answerable questions only while actually serving real data;
    synthetic seed questions otherwise (they must match the corpus)."""
    from .serving import REAL_QUESTIONS

    if (serving or {}).get("state") == "real" and project_id in REAL_QUESTIONS:
        return list(REAL_QUESTIONS[project_id])
    info = INFO_BY_ID.get(project_id)
    return list(info["questions"]) if info else []


def _badge(info: dict, serving: dict | None = None) -> str:
    ds = dataset_info(info["id"], serving)
    label = ds.get("mode") or f"Dataset: {ds['name']}"
    if ds.get("kind") == "real" and ds.get("attribution"):
        label += f" · {ds['attribution']}"
    if ds.get("license"):
        label += f" · {ds['license']}"
    if ds.get("count"):
        label += f" · {ds['count']} records"
    if ds.get("url"):
        return (
            f'<a class="badge" href="{html.escape(ds["url"], quote=True)}" '
            f'rel="noopener noreferrer">{html.escape(label)}</a>'
        )
    return f'<span class="badge">{html.escape(label)}</span>'


_CSS = """
 :root{color-scheme:light}
 *{box-sizing:border-box}
 body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;color:#1a1d21;background:#f7f8f9}
 header{background:#fff;border-bottom:1px solid #e2e5e8;padding:28px 24px}
 main{max-width:960px;margin:0 auto;padding:24px}
 h1{margin:0 0 8px;font-size:28px} .sub{color:#555;max-width:760px;line-height:1.5}
 .banner{background:#fff8e6;border:1px solid #e6cf8a;border-radius:8px;padding:12px 16px}
 .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}
 .card{background:#fff;border:1px solid #e2e5e8;border-radius:10px;padding:20px;display:flex;flex-direction:column;gap:8px}
 .card h2{margin:0;font-size:19px} .card h2 a{color:inherit;text-decoration:none}
 .card h2 a:hover{text-decoration:underline}
 .use{color:#0b5cad;font-weight:600;margin:0}
 .why{color:#444;line-height:1.5;margin:0;flex:1}
 .badge{display:inline-block;background:#eef3f8;border:1px solid #cfdde9;color:#234;
   border-radius:999px;padding:3px 10px;font-size:12px;text-decoration:none;width:fit-content}
 .cta{display:inline-block;margin-top:6px;padding:10px 18px;border-radius:6px;background:#0b5cad;
   color:#fff;font-weight:600;text-decoration:none;width:fit-content}
 .cta:hover{background:#094a8a} a{color:#0b5cad}
 .cta:focus-visible,a:focus-visible,button:focus-visible,textarea:focus-visible{outline:3px solid #7ab3e0;outline-offset:2px}
 footer{color:#666;font-size:13px;padding:24px;text-align:center;line-height:1.6}
 /* chat */
 .chat-wrap{max-width:820px;margin:0 auto;padding:20px 16px 32px}
 .chat-head{background:#fff;border:1px solid #e2e5e8;border-radius:10px;padding:18px 20px;margin-bottom:14px}
 .chat-head h1{font-size:22px} .back{font-size:14px;text-decoration:none}
 .chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
 .chip{border:1px solid #c9ced4;background:#fff;border-radius:999px;padding:7px 13px;
   font-size:13px;cursor:pointer;color:#1a1d21}
 .chip:hover{border-color:#0b5cad;color:#0b5cad}
 #log{display:flex;flex-direction:column;gap:12px;min-height:200px}
 .msg{max-width:88%;padding:12px 16px;border-radius:12px;line-height:1.55;white-space:pre-wrap;word-break:break-word}
 .msg.user{align-self:flex-end;background:#0b5cad;color:#fff;border-bottom-right-radius:4px}
 .msg.assistant{align-self:flex-start;background:#fff;border:1px solid #e2e5e8;border-bottom-left-radius:4px}
 .msg.abstained{border-color:#e6cf8a;background:#fffdf4}
 .meta{font-size:12px;color:#666;margin-top:8px}
 .abstain-tag{display:inline-block;background:#fff3d6;border:1px solid #e6cf8a;border-radius:4px;
   padding:1px 7px;font-weight:600;color:#6b5510}
 details{margin-top:10px;font-size:13px} summary{cursor:pointer;color:#0b5cad;font-weight:600}
 .cite{border-left:3px solid #cfdde9;padding:6px 10px;margin:8px 0;color:#333}
 .cite .where{color:#666;font-size:12px}
 .trace{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;color:#444;
   white-space:pre-wrap;word-break:break-word}
 .actions{margin-top:8px} .actions button{border:1px solid #c9ced4;background:#fff;border-radius:6px;
   padding:4px 10px;font-size:12px;cursor:pointer}
 .composer{display:flex;gap:8px;margin-top:16px;position:sticky;bottom:12px}
 .composer textarea{flex:1;padding:11px 13px;border:1px solid #c9ced4;border-radius:8px;
   font:inherit;font-size:15px;resize:vertical;min-height:46px;background:#fff}
 .composer button{padding:11px 20px;border:0;border-radius:8px;background:#0b5cad;color:#fff;
   font-weight:600;cursor:pointer} .composer button:disabled{opacity:.55;cursor:wait}
 .toolbar{display:flex;justify-content:space-between;align-items:center;margin-top:10px}
 .toolbar button{border:1px solid #c9ced4;background:#fff;border-radius:6px;padding:6px 12px;cursor:pointer}
 .note{color:#666;font-size:12px}
 .recruiter{color:#333;background:#eef3f8;border:1px solid #cfdde9;border-radius:8px;padding:12px 16px;line-height:1.55;max-width:860px}
 .intro{display:grid;gap:8px;margin:10px 0 14px}
 .intro div{display:grid;grid-template-columns:150px 1fr;gap:10px}
 .intro dt{font-weight:700;color:#0b5cad} .intro dd{margin:0;color:#333;line-height:1.5}
 .starters-label{font-weight:600;color:#333;font-size:14px}
 @media (max-width:640px){.intro div{grid-template-columns:1fr;gap:2px}}
 @media (max-width:640px){.msg{max-width:96%} h1{font-size:23px} main{padding:16px}}
"""


def landing_html(demo_mode: bool, serving: dict | None = None) -> str:
    cards = "\n".join(
        f"""<section class="card" id="{p['id']}">
  <h2><a href="/chat/{p['id']}">{html.escape(p['technique'])}</a></h2>
  <p class="use">{html.escape(p['use_case'])}</p>
  <p class="why"><strong>Problem:</strong> {html.escape(p['problem'])}</p>
  {_badge(p, (serving or {}).get(p['id']))}
  <a class="cta" href="/chat/{p['id']}">Open chatbot</a>
</section>"""
        for p in PROJECT_INFO
    )
    banner = (
        '<p class="banner"><strong>Demo mode.</strong> Each chatbot below is backed by its '
        "project dataset (badge on each card), with mandatory citations and abstention. "
        "No LLM key is exposed to your browser; generation runs server-side when configured, "
        "otherwise answers are extractive and cited.</p>"
        if demo_mode
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Enterprise RAG Suite — 10 aligned projects, one platform</title>
<style>{_CSS}</style></head><body>
<header><main style="padding:0"><h1>Enterprise RAG Suite</h1>
<p class="sub">10 production-grade RAG projects, each aligned to the enterprise use case
where its technique is the right tool — sharing one platform with tenant isolation,
ACLs, mandatory citations, abstention, evals and observability.
Pick a track to open its chatbot.
API docs: <a href="/docs">/docs</a> · Eval: <a href="/eval">/eval</a> · Health: <a href="/health">/health</a></p>
<p class="recruiter"><strong>For recruiters / hiring managers:</strong> this suite shows
10 RAG techniques each matched to the enterprise problem it actually solves — with ACLs,
mandatory citations, abstention instead of hallucination, evals, and a production deploy
(CI/CD, health gates, rollback). Open any chatbot, click a starter question, and check the
evidence. Honest limits: demo-scale data (each badge names its dataset and license; some
are synthetic or local/eval-only), and RAFT is a training pipeline, not a trained model.</p>
{banner}</main></header>
<main><div class="grid">{cards}</div></main>
<footer>MIT licensed. RAFT model not trained (dataset + config + eval harness included);
Self-RAG is an inference-time critic loop. Chat history stays in your browser session only.</footer>
</body></html>"""


def chat_html(project_id: str, demo_mode: bool, serving: dict | None = None) -> str | None:
    info = INFO_BY_ID.get(project_id)
    if info is None:
        return None
    chips = "\n".join(
        f'<button type="button" class="chip" data-q="{html.escape(q, quote=True)}">'
        f"{html.escape(q)}</button>"
        for q in sample_questions(project_id, serving)
    )
    # JSON config embedded safely: project id is from a fixed allowlist.
    config = json.dumps({"projectId": project_id, "demo": demo_mode})
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(info['technique'])} chatbot — {html.escape(info['use_case'])}</title>
<style>{_CSS}</style></head><body>
<div class="chat-wrap">
  <div class="chat-head">
    <a class="back" href="/">&larr; All projects</a>
    <h1>{html.escape(info['technique'])} — {html.escape(info['use_case'])}</h1>
    <dl class="intro">
      <div><dt>Problem</dt><dd>{html.escape(info['problem'])}</dd></div>
      <div><dt>How it works</dt><dd>{html.escape(info['how'])}</dd></div>
      <div><dt>Why this technique</dt><dd>{html.escape(info['why'])}</dd></div>
    </dl>
    {_badge(info, serving)}
    <div class="chips" aria-label="Suggested questions"><span class="starters-label">Try asking:</span>{chips}</div>
  </div>
  <div id="log" aria-live="polite" aria-label="Chat transcript"></div>
  <form class="composer" id="composer">
    <label class="note" for="q" style="position:absolute;left:-9999px">Your question</label>
    <textarea id="q" rows="2" maxlength="2000" placeholder="Ask a question… (Enter to send, Shift+Enter for a new line)"></textarea>
    <button type="submit" id="send">Send</button>
  </form>
  <div class="toolbar">
    <span class="note">History is kept in this browser session only — nothing is stored on the server.</span>
    <button type="button" id="clear">Clear chat</button>
  </div>
</div>
<footer>Answers cite their sources or abstain. Dataset badge above names the backing data and license.</footer>
<script>
const CFG = {config};
const log = document.getElementById('log');
const input = document.getElementById('q');
const sendBtn = document.getElementById('send');
const storeKey = 'ragchat:' + CFG.projectId;
let history = [];
try {{ history = JSON.parse(sessionStorage.getItem(storeKey) || '[]'); }} catch (e) {{ history = []; }}

function el(tag, cls, text) {{
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}}
function save() {{ try {{ sessionStorage.setItem(storeKey, JSON.stringify(history.slice(-50))); }} catch (e) {{}} }}

function renderAssistant(d) {{
  const box = el('div', 'msg assistant' + (d.abstained ? ' abstained' : ''));
  box.appendChild(el('div', '', d.answer || ''));
  const meta = el('div', 'meta');
  if (d.abstained) meta.appendChild(el('span', 'abstain-tag', 'Abstained — not enough evidence'));
  const bits = [];
  if (d.confidence !== undefined) bits.push('confidence ' + d.confidence);
  if (d.trace && d.trace.generation) bits.push('generation: ' + d.trace.generation);
  meta.appendChild(el('span', '', (d.abstained ? '  ' : '') + bits.join(' · ')));
  box.appendChild(meta);
  if (d.citations && d.citations.length) {{
    const det = el('details');
    det.appendChild(el('summary', '', 'Citations (' + d.citations.length + ')'));
    d.citations.forEach(function (c, i) {{
      const cite = el('div', 'cite');
      cite.appendChild(el('div', '', '[' + (i + 1) + '] ' + (c.title || c.doc_id || 'source')));
      const where = [c.section, c.page ? 'page ' + c.page : '', c.region || '', c.modality || '']
        .filter(Boolean).join(' · ');
      if (where) cite.appendChild(el('div', 'where', where));
      if (c.snippet) cite.appendChild(el('div', '', c.snippet));
      det.appendChild(cite);
    }});
    box.appendChild(det);
  }}
  if (d.trace && Object.keys(d.trace).length) {{
    const det = el('details');
    det.appendChild(el('summary', '', 'Technique trace'));
    det.appendChild(el('div', 'trace', JSON.stringify(d.trace, null, 2)));
    box.appendChild(det);
  }}
  const actions = el('div', 'actions');
  const copy = el('button', '', 'Copy answer');
  copy.type = 'button';
  copy.addEventListener('click', function () {{
    const done = function () {{ copy.textContent = 'Copied'; setTimeout(function(){{copy.textContent='Copy answer';}}, 1500); }};
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(d.answer || '').then(done, done);
    }} else {{ done(); }}
  }});
  actions.appendChild(copy);
  box.appendChild(actions);
  log.appendChild(box);
  box.scrollIntoView({{behavior: 'smooth', block: 'end'}});
}}
function renderUser(text) {{
  const box = el('div', 'msg user', text);
  log.appendChild(box);
  box.scrollIntoView({{behavior: 'smooth', block: 'end'}});
}}
history.forEach(function (turn) {{
  if (turn.role === 'user') renderUser(turn.text); else renderAssistant(turn.data);
}});

async function ask(question) {{
  renderUser(question);
  history.push({{role: 'user', text: question}}); save();
  const typing = el('div', 'msg assistant', 'Thinking…');
  log.appendChild(typing);
  sendBtn.disabled = true;
  try {{
    const r = await fetch('/projects/' + CFG.projectId + '/ask', {{
      method: 'POST',
      headers: {{'content-type': 'application/json', 'x-departments': 'all-staff,hr'}},
      body: JSON.stringify({{query: question}})
    }});
    const d = await r.json().catch(function () {{ return {{}}; }});
    typing.remove();
    if (!r.ok) {{
      renderAssistant({{answer: 'Request failed (' + r.status + '): ' + (d.error || d.detail || 'try again shortly'),
        abstained: false, citations: [], trace: {{}}}});
      return;
    }}
    history.push({{role: 'assistant', data: d}}); save();
    renderAssistant(d);
  }} catch (e) {{
    typing.remove();
    renderAssistant({{answer: 'Network error — please try again.', abstained: false, citations: [], trace: {{}}}});
  }} finally {{
    sendBtn.disabled = false;
    input.focus();
  }}
}}
document.getElementById('composer').addEventListener('submit', function (ev) {{
  ev.preventDefault();
  const q = input.value.trim();
  if (!q) return;
  input.value = '';
  ask(q);
}});
input.addEventListener('keydown', function (ev) {{
  if (ev.key === 'Enter' && !ev.shiftKey) {{
    ev.preventDefault();
    document.getElementById('composer').requestSubmit();
  }}
}});
document.querySelectorAll('.chip').forEach(function (chip) {{
  chip.addEventListener('click', function () {{ ask(chip.getAttribute('data-q')); }});
}});
document.getElementById('clear').addEventListener('click', function () {{
  history = []; save(); log.replaceChildren(); input.focus();
}});
input.focus();
</script></body></html>"""

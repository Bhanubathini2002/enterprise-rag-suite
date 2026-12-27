"""Demo landing page: all 10 projects, why-this-technique, live try-it.
Neutral, professional, no external assets (works offline / in a Space)."""

PROJECT_CARDS = [
    (
        "semantic-hr",
        "Semantic RAG",
        "HR policy & benefits assistant",
        "Employees paraphrase; meaning must beat exact terms. Department ACLs hide compensation bands from non-HR.",
        "how much time off can I take each year",
    ),
    (
        "hybrid-legal",
        "Hybrid RAG",
        "Legal contract & compliance clause search",
        "Clause numbers and defined terms are exact-match problems; meaning alone misses them. BM25 + vector + RRF + rerank.",
        "Clause 9.4.2 indemnification cap",
    ),
    (
        "graph-aml",
        "Graph RAG",
        "AML / fraud investigation",
        "Fraud is a network, not a document. Multi-hop traversal returns path evidence an analyst can audit.",
        "investigate Alice for fraud links",
    ),
    (
        "hierarchical-filings",
        "Hierarchical RAG",
        "10-K / regulatory filing & manual Q&A",
        "Huge structured documents need section-level routing before chunk search, then parent-context expansion.",
        "how much did revenue grow and what is gross margin",
    ),
    (
        "multimodal-claims",
        "Multimodal RAG",
        "Insurance claims evidence",
        "Evidence is photos, tables and diagrams, not just text. Citations carry page and region.",
        "what damage does the kitchen photo show",
    ),
    (
        "agentic-servicedesk",
        "Agentic RAG",
        "IT service desk / incident resolution",
        "Resolution needs tools (ticket, CMDB, runbooks), a plan, verification, and escalation when unsure.",
        "resolve INC-501 VPN login fails",
    ),
    (
        "corrective-support",
        "Corrective RAG (CRAG)",
        "Regulated customer support",
        "Regulated answers must grade their own retrieval, rewrite, fall back to approved sources, or abstain.",
        "can I cancel my regulated credit agreement in the cooling-off period",
    ),
    (
        "selfrag-clinical",
        "Self-RAG",
        "Pharma / clinical-protocol assistant",
        "High-stakes protocol answers need a reflection loop: retrieve-or-not, relevance/support/utility, cite-or-abstain.",
        "what dose of study medication do participants receive",
    ),
    (
        "adaptive-router",
        "Adaptive RAG",
        "Global employee assistant router",
        "Not every question deserves an agent. Route by complexity under a cost-latency-quality policy, with rationale.",
        "investigate and resolve INC-501 and compare with INC-502",
    ),
    (
        "raft-underwriting",
        "RAFT (advanced)",
        "Insurance underwriting domain adaptation",
        "Teach the model to ignore distractors and cite the oracle doc: RAFT dataset, LoRA config, eval vs base RAG.",
        "smoker loading tobacco underwriting",
    ),
]


def landing_html(demo_mode: bool) -> str:
    cards = "\n".join(
        f"""<section class="card" id="{pid}">
  <h2>{tech}</h2><p class="use">{use}</p><p>{why}</p>
  <div class="try"><input id="q-{pid}" value="{example}" aria-label="Question for {tech}">
  <button onclick="ask('{pid}')">Ask</button></div>
  <pre id="a-{pid}" class="answer" hidden></pre>
</section>"""
        for pid, tech, use, why, example in PROJECT_CARDS
    )
    banner = (
        '<p class="banner"><strong>Demo mode.</strong> Synthetic seed data only, '
        "deterministic local provider — no LLM or API keys. Connect your own "
        "providers, pgvector and SSO for production (see the repo README).</p>"
        if demo_mode
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Enterprise RAG Suite — 10 aligned projects, one platform</title>
<style>
 body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;color:#1a1d21;background:#f7f8f9}}
 header{{background:#fff;border-bottom:1px solid #e2e5e8;padding:32px 24px}}
 main{{max-width:960px;margin:0 auto;padding:24px}}
 h1{{margin:0 0 8px;font-size:28px}} .sub{{color:#555;max-width:760px;line-height:1.5}}
 .banner{{background:#fff8e6;border:1px solid #e6cf8a;border-radius:8px;padding:12px 16px}}
 .card{{background:#fff;border:1px solid #e2e5e8;border-radius:10px;padding:20px;margin:16px 0}}
 .card h2{{margin:0;font-size:19px}} .use{{color:#0b5cad;font-weight:600;margin:4px 0 8px}}
 .try{{display:flex;gap:8px;margin-top:12px}} input{{flex:1;padding:9px 12px;border:1px solid #c9ced4;border-radius:6px;font-size:14px}}
 button{{padding:9px 18px;border:0;border-radius:6px;background:#0b5cad;color:#fff;font-weight:600;cursor:pointer}}
 .answer{{white-space:pre-wrap;background:#f2f4f6;border-radius:6px;padding:12px;font-size:13px;line-height:1.5}}
 footer{{color:#666;font-size:13px;padding:24px;text-align:center}}
 a{{color:#0b5cad}}
</style></head><body>
<header><main style="padding:0"><h1>Enterprise RAG Suite</h1>
<p class="sub">10 production-grade RAG projects, each aligned to the enterprise use case
where its technique is the right tool — sharing one platform with tenant isolation,
ACLs, mandatory citations, abstention, evals and observability.
API docs: <a href="/docs">/docs</a> · Eval: <a href="/eval">/eval</a> · Health: <a href="/health">/health</a></p>
{banner}</main></header>
<main>{cards}</main>
<footer>MIT licensed. Synthetic data only in this demo. RAFT model not trained (dataset + config + eval harness included); Self-RAG is an inference-time critic loop.</footer>
<script>
async function ask(pid){{
  const q=document.getElementById('q-'+pid).value, out=document.getElementById('a-'+pid);
  out.hidden=false; out.textContent='Asking…';
  try{{
    const r=await fetch('/projects/'+pid+'/ask',{{method:'POST',
      headers:{{'content-type':'application/json','x-departments':'all-staff,hr'}},
      body:JSON.stringify({{query:q}})}});
    const d=await r.json();
    if(!r.ok){{out.textContent='Error '+r.status+': '+JSON.stringify(d);return;}}
    let t=d.answer+'\\n\\nAbstained: '+d.abstained+' · Confidence: '+d.confidence;
    if(d.citations&&d.citations.length) t+='\\nCitations: '+d.citations.map(c=>
      c.title+(c.page?' p.'+c.page:'')+(c.region?' ['+c.region+']':'')).join(' | ');
    if(d.trace) t+='\\nTrace: '+JSON.stringify(d.trace).slice(0,600);
    out.textContent=t;
  }}catch(e){{out.textContent='Request failed: '+e;}}
}}
</script></body></html>"""

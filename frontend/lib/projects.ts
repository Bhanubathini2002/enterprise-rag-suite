// Mirror of src/ragsuite/ui.py PROJECT_INFO (landing/chat copy + suggestions).
// Dataset badges are fetched live from the FastAPI metadata endpoint.
export interface ProjectInfo {
  id: string;
  technique: string;
  use_case: string;
  why: string;
  questions: string[];
}
export const PROJECTS: ProjectInfo[] = [
  {
    "id": "semantic-hr",
    "technique": "Semantic RAG",
    "use_case": "HR policy & benefits assistant",
    "why": "Employees paraphrase; meaning must beat exact terms. Department ACLs hide compensation bands from non-HR.",
    "questions": [
      "how much time off can I take each year",
      "what happens if I am sick for a week",
      "does the company help pay for health insurance and retirement"
    ]
  },
  {
    "id": "hybrid-legal",
    "technique": "Hybrid RAG",
    "use_case": "Legal contract & compliance clause search",
    "why": "Clause numbers and defined terms are exact-match problems; meaning alone misses them. BM25 + vector + RRF + rerank.",
    "questions": [
      "Clause 9.4.2 indemnification cap",
      "what are the confidentiality obligations",
      "when can either party terminate the agreement"
    ]
  },
  {
    "id": "graph-aml",
    "technique": "Graph RAG",
    "use_case": "AML / fraud investigation",
    "why": "Fraud is a network, not a document. Multi-hop traversal returns path evidence an analyst can audit.",
    "questions": [
      "investigate Alice for fraud links",
      "who shares a device with Alice",
      "trace Carol to merchants she paid"
    ]
  },
  {
    "id": "hierarchical-filings",
    "technique": "Hierarchical RAG",
    "use_case": "10-K / regulatory filing & manual Q&A",
    "why": "Huge structured documents need section-level routing before chunk search, then parent-context expansion.",
    "questions": [
      "how much did revenue grow and what is gross margin",
      "what are the main risk factors",
      "what did management say about liquidity"
    ]
  },
  {
    "id": "multimodal-claims",
    "technique": "Multimodal RAG",
    "use_case": "Insurance claims evidence",
    "why": "Evidence is photos, tables and diagrams, not just text. Citations carry page and region.",
    "questions": [
      "what damage does the kitchen photo show",
      "what is the total claimed amount in the table",
      "where is the water damage located in the diagram"
    ]
  },
  {
    "id": "agentic-servicedesk",
    "technique": "Agentic RAG",
    "use_case": "IT service desk / incident resolution",
    "why": "Resolution needs tools (ticket, CMDB, runbooks), a plan, verification, and escalation when unsure.",
    "questions": [
      "resolve INC-501 VPN login fails",
      "my laptop will not boot, what should I do",
      "check the status of INC-502"
    ]
  },
  {
    "id": "corrective-support",
    "technique": "Corrective RAG (CRAG)",
    "use_case": "Regulated customer support",
    "why": "Regulated answers must grade their own retrieval, rewrite, fall back to approved sources, or abstain.",
    "questions": [
      "can I cancel my regulated credit agreement in the cooling-off period",
      "how do I complain about a charge",
      "what is the weather on Mars"
    ]
  },
  {
    "id": "selfrag-clinical",
    "technique": "Self-RAG",
    "use_case": "Pharma / clinical-protocol assistant",
    "why": "High-stakes protocol answers need a reflection loop: retrieve-or-not, relevance/support/utility, cite-or-abstain.",
    "questions": [
      "what dose of study medication do participants receive",
      "who is eligible to join the study",
      "hello, how are you"
    ]
  },
  {
    "id": "adaptive-router",
    "technique": "Adaptive RAG",
    "use_case": "Global employee assistant router",
    "why": "Not every question deserves an agent. Route by complexity under a cost-latency-quality policy, with rationale.",
    "questions": [
      "investigate and resolve INC-501 and compare with INC-502",
      "how much annual leave do I get",
      "resolve INC-501 VPN login fails"
    ]
  },
  {
    "id": "raft-underwriting",
    "technique": "RAFT (advanced)",
    "use_case": "Insurance underwriting domain adaptation",
    "why": "Teach the model to ignore distractors and cite the oracle doc: RAFT dataset, LoRA config, eval vs base RAG.",
    "questions": [
      "smoker loading tobacco underwriting",
      "how are pre-existing conditions handled",
      "what loading applies to hazardous occupations"
    ]
  }
];
export const PROJECT_BY_ID: Record<string, ProjectInfo> = Object.fromEntries(
  PROJECTS.map((p) => [p.id, p]),
);
export interface DatasetInfo {
  name: string;
  license?: string;
  url?: string;
  count?: number | null;
  chunks?: number | null;
  commercial_use?: string;
  login_required?: boolean;
  attribution?: string;
  mode?: string;
  kind?: string;
  serving?: string; // synthetic | loading | real | fallback (actual API state)
  disclaimer?: string;
  real_dataset?: string;
}
export const SYNTHETIC_DATASET: DatasetInfo = {
  name: "Synthetic seed data",
  license: "MIT (this repo)",
  kind: "synthetic",
};

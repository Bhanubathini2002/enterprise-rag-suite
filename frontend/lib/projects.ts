// Mirror of src/ragsuite/ui.py PROJECT_INFO (landing/chat copy + suggestions).
// Dataset badges are fetched live from the FastAPI metadata endpoint.
export interface ProjectInfo {
  id: string;
  technique: string;
  use_case: string;
  problem: string;
  how: string;
  why: string;
  questions: string[];
}
export const PROJECTS: ProjectInfo[] = [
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
      "does the company help pay for health insurance and retirement"
    ]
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
      "when can either party terminate the agreement"
    ]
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
      "trace Carol to merchants she paid"
    ]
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
      "what did management say about liquidity"
    ]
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
      "where is the water damage located in the diagram"
    ]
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
      "check the status of INC-502"
    ]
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
      "what is the weather on Mars"
    ]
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
      "hello, how are you"
    ]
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
      "resolve INC-501 VPN login fails"
    ]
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

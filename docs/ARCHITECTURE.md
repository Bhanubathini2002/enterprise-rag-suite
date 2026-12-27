# Architecture

```mermaid
flowchart LR
  subgraph Edge
    UI[Demo UI /] --> API
    Client[API client] -->|API key / JWT| API[FastAPI platform]
  end
  API --> MW[Middleware: auth, rate limit, size limit,<br/>security headers, request-id, metrics, tracing]
  MW --> PR[Principal: tenant + departments]
  PR --> REG[Project registry x10]
  REG --> CORE[Shared core]
  CORE --> VS[(Vector store<br/>in-memory / pgvector)]
  CORE --> BM[(BM25 index)]
  CORE --> GR[(Graph store)]
  CORE --> HI[(Hierarchy index)]
  CORE --> PROV[Providers: LLM/embed/rerank/vision<br/>local fakes · OpenAI-compatible HTTP]
  API --> OBS[/metrics · structured logs · spans/]
```

```mermaid
sequenceDiagram
  participant C as Client
  participant A as API
  participant P as Project
  participant R as Retrieval (ACL-filtered)
  C->>A: POST /projects/{id}/ask
  A->>A: auth + rate limit + principal
  A->>P: ask(query, principal)
  P->>R: search (tenant/ACL/metadata filter BEFORE scoring)
  R-->>P: hits
  P->>P: technique logic (fusion / traversal / grading / reflection / routing)
  P-->>A: Answer + citations or abstention + trace
  A-->>C: JSON + x-request-id
```

## Decisions
See `docs/adr/`. Key invariants: ACL before scoring on every path; citations
mandatory; abstention is success; retrieved content is data, never instructions;
providers are interfaces, fakes are deterministic and offline.

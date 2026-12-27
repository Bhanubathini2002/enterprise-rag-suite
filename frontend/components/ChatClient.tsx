"use client";

import { useEffect, useState } from "react";
import {
  CopilotChat,
  CopilotKitProvider,
  useAgent,
} from "@copilotkit/react-core/v2";
import type { ProjectInfo } from "@/lib/projects";
import type { RagCitation } from "@/lib/rag-agent";

interface Evidence {
  abstained: boolean;
  confidence: number;
  citations: RagCitation[];
  trace: Record<string, unknown>;
}

/** Clickable starter questions — state-aware list from the API (real-data
 * questions only while that project actually serves real data). */
function StarterQuestions({
  projectId,
  questions,
}: {
  projectId: string;
  questions: string[];
}) {
  const { agent } = useAgent({ agentId: projectId });
  if (!questions.length) return null;
  const ask = (q: string) => {
    if (!agent) return;
    agent.addMessage({ id: crypto.randomUUID(), role: "user", content: q });
    void agent.runAgent();
  };
  return (
    <div className="starters">
      <span className="starters-label">Try asking:</span>
      {questions.map((q) => (
        <button key={q} type="button" className="chip" onClick={() => ask(q)}>
          {q}
        </button>
      ))}
    </div>
  );
}

function EvidencePanel({ projectId }: { projectId: string }) {
  const { agent } = useAgent({ agentId: projectId });
  const [evidence, setEvidence] = useState<Evidence | null>(null);

  useEffect(() => {
    if (!agent) return;
    const sub = agent.subscribe({
      onCustomEvent: ({ event }) => {
        if (event.name === "rag_evidence") {
          setEvidence(event.value as Evidence);
        }
      },
    });
    return () => sub.unsubscribe();
  }, [agent]);

  if (!evidence) {
    return (
      <p className="note">
        Citations, confidence and the technique trace for the latest answer will
        appear here.
      </p>
    );
  }
  return (
    <section
      className={`evidence${evidence.abstained ? " abstained" : ""}`}
      aria-label="Latest answer evidence"
    >
      <h2>
        {evidence.abstained
          ? "Abstained — not enough approved evidence"
          : "Evidence for the latest answer"}
      </h2>
      <p className="note" style={{ marginTop: 0 }}>
        Confidence {evidence.confidence}
        {typeof evidence.trace.generation === "string"
          ? ` · generation: ${evidence.trace.generation}`
          : ""}
      </p>
      {evidence.citations.map((c, i) => (
        <div className="cite" key={`${c.chunk_id || i}`}>
          <div>
            [{i + 1}] {c.title || c.doc_id || "source"}
          </div>
          <div className="where">
            {[c.section, c.page ? `page ${c.page}` : "", c.region || "", c.modality || ""]
              .filter(Boolean)
              .join(" · ")}
          </div>
          {c.snippet ? <div>{c.snippet}</div> : null}
        </div>
      ))}
      <details>
        <summary>Technique trace</summary>
        <div className="trace">{JSON.stringify(evidence.trace, null, 2)}</div>
      </details>
    </section>
  );
}

export default function ChatClient({
  project,
  questions,
}: {
  project: ProjectInfo;
  questions?: string[];
}) {
  return (
    <CopilotKitProvider runtimeUrl="/api/copilotkit" agentId={project.id}>
      <StarterQuestions
        projectId={project.id}
        questions={questions?.length ? questions : project.questions}
      />
      <div className="chat-box">
        <CopilotChat
          agentId={project.id}
          labels={{
            chatInputPlaceholder: "Ask a question…",
          }}
        />
      </div>
      <EvidencePanel projectId={project.id} />
      <p className="note">
        History is kept in this browser session only — nothing is stored on the
        server.
      </p>
    </CopilotKitProvider>
  );
}

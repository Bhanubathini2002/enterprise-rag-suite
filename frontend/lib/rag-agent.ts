/**
 * AG-UI agent adapter: CopilotKit is the chat UI, FastAPI stays the brain.
 * Each registered agent (one per RAG project) forwards the user's question to
 * POST {RAG_API_URL}/projects/{id}/ask and streams back the grounded answer
 * plus a `rag_evidence` custom event carrying citations/trace/abstention for
 * the evidence panel. No LLM key lives here — generation (Grok proxy) happens
 * server-side in FastAPI when configured there.
 */
import {
  AbstractAgent,
  EventType,
  type BaseEvent,
  type RunAgentInput,
} from "@ag-ui/client";
import { Observable } from "rxjs";
import { requestContext } from "./request-context";

export interface RagCitation {
  chunk_id?: string;
  doc_id?: string;
  title?: string;
  section?: string;
  page?: number | null;
  region?: string;
  modality?: string;
  snippet?: string;
}

export interface RagAnswer {
  project: string;
  query: string;
  answer: string;
  citations: RagCitation[];
  abstained: boolean;
  confidence: number;
  trace: Record<string, unknown>;
}

const RAG_API_URL = (process.env.RAG_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export class RagProjectAgent extends AbstractAgent {
  constructor(private projectId: string) {
    super();
  }

  override clone(): RagProjectAgent {
    const copy = super.clone() as RagProjectAgent;
    copy.projectId = this.projectId;
    return copy;
  }

  run(input: RunAgentInput): Observable<BaseEvent> {
    const projectId = this.projectId;
    return new Observable<BaseEvent>((subscriber) => {
      const controller = new AbortController();
      const { threadId, runId } = input;
      const lastUser = [...input.messages].reverse().find((m) => m.role === "user");
      const question =
        typeof lastUser?.content === "string" ? lastUser.content.slice(0, 2000) : "";

      subscriber.next({ type: EventType.RUN_STARTED, threadId, runId });

      const headers: Record<string, string> = {
        "content-type": "application/json",
        "x-departments": "all-staff,hr",
      };
      // Preserve the real client IP for FastAPI per-IP abuse caps; the API
      // only trusts this when TRUST_FORWARDED_FOR=1 (compose-internal only).
      const clientIp = requestContext.getStore()?.clientIp;
      if (clientIp) headers["x-forwarded-for"] = clientIp;
      if (process.env.RAG_API_KEY) headers["x-api-key"] = process.env.RAG_API_KEY;

      fetch(`${RAG_API_URL}/projects/${projectId}/ask`, {
        method: "POST",
        headers,
        body: JSON.stringify({ query: question }),
        signal: controller.signal,
      })
        .then(async (res) => {
          if (!res.ok) {
            throw new Error(`RAG API ${res.status}`);
          }
          return (await res.json()) as RagAnswer;
        })
        .then((ans) => {
          const messageId = crypto.randomUUID();
          subscriber.next({
            type: EventType.TEXT_MESSAGE_START,
            messageId,
            role: "assistant",
          });
          subscriber.next({
            type: EventType.TEXT_MESSAGE_CONTENT,
            messageId,
            delta: ans.answer,
          });
          subscriber.next({ type: EventType.TEXT_MESSAGE_END, messageId });
          // Evidence for the citations/trace panel (generative-UI style
          // custom event; rendered by the chat page, never executed).
          subscriber.next({
            type: EventType.CUSTOM,
            name: "rag_evidence",
            value: {
              project: ans.project,
              abstained: ans.abstained,
              confidence: ans.confidence,
              citations: ans.citations,
              trace: ans.trace,
            },
          } as BaseEvent);
          subscriber.next({ type: EventType.RUN_FINISHED, threadId, runId });
          subscriber.complete();
        })
        .catch((error) => {
          if (controller.signal.aborted) return;
          const messageId = crypto.randomUUID();
          subscriber.next({
            type: EventType.TEXT_MESSAGE_START,
            messageId,
            role: "assistant",
          });
          subscriber.next({
            type: EventType.TEXT_MESSAGE_CONTENT,
            messageId,
            delta:
              "The retrieval service is unavailable right now. Please try again shortly.",
          });
          subscriber.next({ type: EventType.TEXT_MESSAGE_END, messageId });
          subscriber.next({ type: EventType.RUN_FINISHED, threadId, runId });
          subscriber.complete();
          void error;
        });

      return () => controller.abort();
    });
  }
}

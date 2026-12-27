/**
 * Self-hosted CopilotKit runtime (open source, MIT — no Copilot Cloud).
 * Registers one AG-UI agent per RAG project; each forwards to the FastAPI
 * ask endpoint, which owns retrieval, citations, abstention and the optional
 * server-side Grok-proxy generation.
 */
import {
  CopilotRuntime,
  InMemoryAgentRunner,
  createCopilotRuntimeHandler,
} from "@copilotkit/runtime/v2";
import { PROJECTS } from "@/lib/projects";
import { RagProjectAgent } from "@/lib/rag-agent";
import { requestContext } from "@/lib/request-context";

const runtime = new CopilotRuntime({
  agents: Object.fromEntries(
    PROJECTS.map((p) => [p.id, new RagProjectAgent(p.id)]),
  ),
  runner: new InMemoryAgentRunner(),
});

const handler = createCopilotRuntimeHandler({
  runtime,
  basePath: "/api/copilotkit",
});

function withClientIp(req: Request): Promise<Response> {
  const clientIp =
    req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ||
    req.headers.get("x-real-ip") ||
    undefined;
  return requestContext.run({ clientIp }, () => handler(req));
}

export const GET = withClientIp;
export const POST = withClientIp;
export const PATCH = withClientIp;
export const DELETE = withClientIp;

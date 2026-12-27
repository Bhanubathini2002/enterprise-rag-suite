const RAG_API_URL = (process.env.RAG_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

/** Public health: frontend up + FastAPI brain reachable. */
export async function GET() {
  try {
    const res = await fetch(`${RAG_API_URL}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) throw new Error(String(res.status));
    return Response.json({ status: "ok", api: "ok" });
  } catch {
    return Response.json({ status: "degraded", api: "unreachable" }, { status: 503 });
  }
}

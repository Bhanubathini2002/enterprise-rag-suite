const RAG_API_URL = (process.env.RAG_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

/** Public readiness: per-project serving state (real/loading/fallback/
 * synthetic) from the FastAPI brain. No secrets, no dataset rows. */
export async function GET() {
  try {
    const res = await fetch(`${RAG_API_URL}/ready`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    const body = await res.json();
    return Response.json(body, { status: res.ok ? 200 : 503 });
  } catch {
    return Response.json({ status: "degraded", api: "unreachable" }, { status: 503 });
  }
}

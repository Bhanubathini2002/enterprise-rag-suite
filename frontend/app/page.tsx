import Link from "next/link";
import { PROJECTS } from "@/lib/projects";
import { datasetLabel, fetchDataset } from "@/lib/datasets";

export const dynamic = "force-dynamic";

export default async function Landing() {
  const datasets = await Promise.all(PROJECTS.map((p) => fetchDataset(p.id)));
  return (
    <>
      <header className="hero">
        <div className="wrap" style={{ padding: 0 }}>
          <h1>Enterprise RAG Suite</h1>
          <p className="sub">
            10 production-grade RAG projects, each aligned to the enterprise use case
            where its technique is the right tool — sharing one platform with tenant
            isolation, ACLs, mandatory citations, abstention, evals and observability.
            Pick a track to open its chatbot.
          </p>
          <p className="recruiter">
            <strong>For recruiters / hiring managers:</strong> this suite shows
            10 RAG techniques each matched to the enterprise problem it actually
            solves — with ACLs, mandatory citations, abstention instead of
            hallucination, evals, and a production deploy (CI/CD, health gates,
            rollback). Open any chatbot, click a starter question, and check the
            evidence panel. Honest limits: demo-scale data (each badge names its
            dataset and license; some are synthetic or local/eval-only), and RAFT
            is a training pipeline, not a trained model.
          </p>
        </div>
      </header>
      <main className="wrap">
        <div className="grid">
          {PROJECTS.map((p, i) => (
            <section className="card" key={p.id} id={p.id}>
              <h2>
                <Link href={`/chat/${p.id}`}>{p.technique}</Link>
              </h2>
              <p className="use">{p.use_case}</p>
              <p className="why">
                <strong>Problem:</strong> {p.problem}
              </p>
              {datasets[i].url ? (
                <a className="badge" href={datasets[i].url} rel="noopener noreferrer">
                  {datasetLabel(datasets[i])}
                </a>
              ) : (
                <span className="badge">{datasetLabel(datasets[i])}</span>
              )}
              <Link className="cta" href={`/chat/${p.id}`}>
                Open chatbot
              </Link>
            </section>
          ))}
        </div>
      </main>
      <footer>
        MIT licensed. Chat UI by CopilotKit (open source, self-hosted). RAFT model not
        trained (dataset + config + eval harness included); Self-RAG is an
        inference-time critic loop. Chat history stays in your browser session only.
      </footer>
    </>
  );
}

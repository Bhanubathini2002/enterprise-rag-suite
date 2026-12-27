import Link from "next/link";
import { notFound } from "next/navigation";
import ChatClient from "@/components/ChatClient";
import { PROJECT_BY_ID } from "@/lib/projects";
import { datasetLabel, fetchProjectMeta } from "@/lib/datasets";

export const dynamic = "force-dynamic";

export default async function ChatPage({
  params,
}: {
  params: Promise<{ projectId: string }>;
}) {
  const { projectId } = await params;
  const project = PROJECT_BY_ID[projectId];
  if (!project) notFound();
  const meta = await fetchProjectMeta(projectId);
  const dataset = meta.dataset;
  return (
    <div className="chat-wrap">
      <div className="chat-head">
        <Link className="back" href="/">
          &larr; All projects
        </Link>
        <h1>
          {project.technique} — {project.use_case}
        </h1>
        <dl className="intro">
          <div>
            <dt>Problem</dt>
            <dd>{project.problem}</dd>
          </div>
          <div>
            <dt>How it works</dt>
            <dd>{project.how}</dd>
          </div>
          <div>
            <dt>Why this technique</dt>
            <dd>{project.why}</dd>
          </div>
        </dl>
        {dataset.url ? (
          <a className="badge" href={dataset.url} rel="noopener noreferrer">
            {datasetLabel(dataset)}
          </a>
        ) : (
          <span className="badge">{datasetLabel(dataset)}</span>
        )}
      </div>
      <ChatClient project={project} questions={meta.suggested_questions} />
    </div>
  );
}

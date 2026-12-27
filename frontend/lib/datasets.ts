import { SYNTHETIC_DATASET, type DatasetInfo } from "./projects";

const RAG_API_URL = (process.env.RAG_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

/** Dataset badge from the FastAPI metadata endpoint; honest synthetic fallback. */
export async function fetchDataset(projectId: string): Promise<DatasetInfo> {
  try {
    const headers: Record<string, string> = {};
    if (process.env.RAG_API_KEY) headers["x-api-key"] = process.env.RAG_API_KEY;
    const res = await fetch(`${RAG_API_URL}/projects/${projectId}`, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return SYNTHETIC_DATASET;
    const body = await res.json();
    return (body.dataset as DatasetInfo) || SYNTHETIC_DATASET;
  } catch {
    return SYNTHETIC_DATASET;
  }
}

export function datasetLabel(ds: DatasetInfo): string {
  // Badge mirrors actual API serving state: "answering from <real source>"
  // only when that project really loaded it; synthetic seed otherwise.
  // NC/GPL sources are never implied to carry commercial clearance.
  let label = ds.mode || `Dataset: ${ds.name}`;
  if (ds.kind === "real") {
    if (ds.attribution) label += ` · ${ds.attribution}`;
    if (ds.license) label += ` · ${ds.license}`;
    if (ds.count) label += ` · ${ds.count} records / ${ds.chunks ?? "?"} chunks`;
    if (ds.disclaimer) label += ` · ${ds.disclaimer}`;
  }
  return label;
}

export interface ProjectMeta {
  dataset: DatasetInfo;
  suggested_questions?: string[];
}

export async function fetchProjectMeta(projectId: string): Promise<ProjectMeta> {
  try {
    const headers: Record<string, string> = {};
    if (process.env.RAG_API_KEY) headers["x-api-key"] = process.env.RAG_API_KEY;
    const res = await fetch(`${RAG_API_URL}/projects/${projectId}`, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return { dataset: SYNTHETIC_DATASET };
    const body = await res.json();
    return {
      dataset: (body.dataset as DatasetInfo) || SYNTHETIC_DATASET,
      suggested_questions: body.suggested_questions,
    };
  } catch {
    return { dataset: SYNTHETIC_DATASET };
  }
}

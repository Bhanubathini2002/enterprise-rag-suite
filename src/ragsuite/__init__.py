"""Enterprise RAG suite: 10 aligned projects on one production platform."""

from .core import Answer, BM25Index, Chunk, Principal, VectorStore, rrf
from .projects_a import GraphAML, HierarchicalFilings, HybridLegal, MultimodalClaims, SemanticHR
from .projects_b import (
    AdaptiveRouter,
    AgenticServiceDesk,
    CorrectiveSupport,
    RAFTUnderwriting,
    SelfRAGClinical,
)


def build_registry() -> dict:
    semantic, agent = SemanticHR(), AgenticServiceDesk()
    projects = [
        semantic,
        HybridLegal(),
        GraphAML(),
        HierarchicalFilings(),
        MultimodalClaims(),
        agent,
        CorrectiveSupport(),
        SelfRAGClinical(),
        AdaptiveRouter(semantic, agent),
        RAFTUnderwriting(),
    ]
    return {p.name: p for p in projects}


PROJECT_META = [
    ("semantic-hr", "Semantic RAG", "HR policy & benefits assistant"),
    ("hybrid-legal", "Hybrid RAG", "Legal contract & compliance clause search"),
    ("graph-aml", "Graph RAG", "AML / fraud investigation"),
    ("hierarchical-filings", "Hierarchical RAG", "10-K / regulatory filing & manual Q&A"),
    ("multimodal-claims", "Multimodal RAG", "Insurance claims evidence"),
    ("agentic-servicedesk", "Agentic RAG", "IT service desk / incident resolution"),
    ("corrective-support", "Corrective RAG (CRAG)", "Regulated customer support"),
    ("selfrag-clinical", "Self-RAG", "Pharma / clinical-protocol assistant"),
    ("adaptive-router", "Adaptive RAG", "Global employee assistant router"),
    ("raft-underwriting", "RAFT (advanced)", "Insurance underwriting domain adaptation"),
]
__all__ = [
    "PROJECT_META",
    "Answer",
    "BM25Index",
    "Chunk",
    "Principal",
    "VectorStore",
    "build_registry",
    "rrf",
]

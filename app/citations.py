from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from app.models import SQLResult, RAGResult, RAGHit


@dataclass
class Citation:
    index: int = 0
    source_type: str = ""
    source_label: str = ""
    detail: str = ""
    raw_id: str = ""
    score: float = 0.0


@dataclass
class CitationTracker:
    citations: list[Citation] = field(default_factory=list)
    sql_query: Optional[str] = None
    rag_query: Optional[str] = None

    def add_sql_citation(self, result: SQLResult):
        self.sql_query = result.sql_generated
        for i, row in enumerate(result.rows[:3]):
            self.citations.append(Citation(
                index=len(self.citations) + 1,
                source_type="sales_data",
                source_label="[Source: Sales Data]",
                detail=str(dict(zip(result.columns, row))),
                raw_id=str(i),
                score=1.0,
            ))

    def add_rag_citation(self, result: RAGResult):
        self.rag_query = result.query
        for hit in result.hits[:3]:
            self.citations.append(Citation(
                index=len(self.citations) + 1,
                source_type="drug_knowledge_base",
                source_label="[Source: Drug Knowledge Base]",
                detail=f"Drug: {hit.drug_name} | Composition: {hit.composition}",
                raw_id=hit.document_id,
                score=hit.score,
            ))

    def to_prompt_block(self) -> dict:
        return {
            "total_citations": len(self.citations),
            "sources": [{
                "index": c.index,
                "type": c.source_type,
                "raw_id": c.raw_id,
                "score": c.score,
            } for c in self.citations],
            "sql_query": self.sql_query,
            "rag_query": self.rag_query,
        }

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class RouteType(str, Enum):
    SQL = "sql"
    RAG = "rag"
    HYBRID = "hybrid"
    GENERAL = "general"


class SQLResult(BaseModel):
    sql_generated: str = ""
    rows: list[tuple] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    success: bool = False
    error: Optional[str] = None
    row_count: int = 0


class RAGHit(BaseModel):
    content: str = ""
    metadata: dict[str, str] = Field(default_factory=dict)
    score: float = 0.0
    drug_name: str = ""
    composition: str = ""
    uses: str = ""
    side_effects: str = ""
    manufacturer: str = ""
    document_id: str = ""


class RAGResult(BaseModel):
    query: str = ""
    hits: list[RAGHit] = Field(default_factory=list)
    found: bool = False
    total_hits: int = 0


class RouteDecision(BaseModel):
    route: RouteType = RouteType.GENERAL
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning: str = ""
    refined_question: str = ""
    rag_drug_names: list[str] = Field(default_factory=list)


class GuardrailResult(BaseModel):
    passed: bool = True
    blocked: bool = False
    block_reason: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)
    disclaimer_added: bool = False
    hallucination_detected: bool = False


class ConversationTurn(BaseModel):
    role: str = ""
    content: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PipelineResult(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    question: str = ""
    route: RouteDecision = Field(default_factory=RouteDecision)
    data_sources: list[str] = Field(default_factory=list)
    sql_result: Optional[SQLResult] = None
    rag_result: Optional[RAGResult] = None
    final_answer: str = ""
    guardrail_result: Optional[GuardrailResult] = None
    response_time_ms: float = 0.0
    session_id: str = ""
    fallback_used: bool = False


class AuditRecord(BaseModel):
    question: str = ""
    route_used: RouteType = RouteType.GENERAL
    data_sources_hit: list[str] = Field(default_factory=list)
    sql_retrieved: Optional[str] = None
    rag_retrieved: Optional[list[str]] = None
    final_answer: str = ""
    guardrail_passed: bool = True
    guardrail_warnings: list[str] = Field(default_factory=list)
    response_time_ms: float = 0.0
    session_id: str = ""

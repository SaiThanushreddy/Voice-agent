import logging
import asyncio
import threading
from pathlib import Path
from datetime import datetime
from collections import deque
from app.config import settings
from app.models import AuditRecord, PipelineResult, RouteType

logger = logging.getLogger(__name__)


class AuditLogger:

    def __init__(self, audit_dir: Path):
        self.audit_dir = audit_dir
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._sync_lock = threading.Lock()

    def _daily_file(self) -> Path:
        return self.audit_dir / f"{datetime.now().strftime('%Y-%m-%d')}.jsonl"

    async def log(self, record: AuditRecord) -> None:
        async with self._lock:
            self._write(record)

    def log_sync(self, record: AuditRecord) -> None:
        with self._sync_lock:
            self._write(record)

    def _write(self, record: AuditRecord) -> None:
        log_path = self._daily_file()
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(record.model_dump_json() + "\n")
                f.flush()
        except OSError as e:
            logger.error("Failed to write audit log: %s", e)

    @staticmethod
    def from_pipeline_result(
        result: PipelineResult, session_id: str = ""
    ) -> AuditRecord:
        rag_retrieved = None
        if result.rag_result and result.rag_result.hits:
            rag_retrieved = [
                (
                    getattr(h, "content", "")[:200]
                    if getattr(h, "content", "")
                    else str(getattr(h, "metadata", {}))[:200]
                )
                for h in result.rag_result.hits[:3]
            ]

        sql_retrieved = None
        if result.sql_result:
            sql_retrieved = result.sql_result.sql_generated or None

        data_sources_hit: list[str] = []
        route = result.route.route if result.route else RouteType.GENERAL
        if route in (RouteType.SQL, RouteType.HYBRID):
            data_sources_hit.append("sql_sales_db")
        if route in (RouteType.RAG, RouteType.HYBRID):
            data_sources_hit.append("chromadb_drug_kb")

        guardrail_passed = True
        guardrail_warnings: list[str] = []
        if result.guardrail_result is not None:
            guardrail_passed = result.guardrail_result.passed
            guardrail_warnings = result.guardrail_result.warnings

        return AuditRecord(
            question=result.question,
            route_used=route,
            data_sources_hit=data_sources_hit,
            sql_retrieved=sql_retrieved,
            rag_retrieved=rag_retrieved,
            final_answer=result.final_answer,
            guardrail_passed=guardrail_passed,
            guardrail_warnings=guardrail_warnings,
            response_time_ms=result.response_time_ms,
            session_id=session_id,
        )

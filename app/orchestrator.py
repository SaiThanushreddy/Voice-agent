import logging
import threading
import time
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from openai import OpenAI

from app.config import settings
from app.models import RouteDecision, RouteType, SQLResult, RAGResult, PipelineResult, GuardrailResult
from app.routing import QueryRouter
from app.rag_engine import RAGEngine
from app.guardrails import check_input, check_output, ensure_disclaimer, get_block_fallback
from app.memory import ConversationMemory
from app.audit import AuditLogger
from app.postgres_engine import get_sql_engine

logger = logging.getLogger(__name__)

PHARMA_SYSTEM_PROMPT = (
    "You are a pharmaceutical data assistant. "
    "Answer ONLY using the provided retrieved context. "
    "NEVER fabricate drug properties, side effects, or sales figures. "
    "Label sources: [Source: Sales Data] or [Source: Drug Knowledge Base]. "
    "If no data is available, say so honestly. "
    "Never provide medical advice, diagnoses, or treatment recommendations. "
    "Every response must include: 'Disclaimer: This information is for "
    "reference only and does not constitute medical advice. "
    "Consult a healthcare professional.' "
    "Use natural spoken language — no markdown, no tables, no bullet points."
)


def _extract_hit_field(hit, field: str, default: str = "") -> str:
    val = getattr(hit, field, "")
    if val:
        return str(val)
    meta = getattr(hit, "metadata", {}) or {}
    return str(meta.get(field, default))


def detect_sales_trend(sql_result: SQLResult) -> Optional[str]:
    if not sql_result or not sql_result.success or sql_result.row_count < 2:
        return None

    rows = sql_result.rows
    columns = [c.lower() for c in sql_result.columns]

    date_like = {"date", "month", "year", "hour", "weekday", "weekday_name"}
    value_cols = [c for c in columns if c not in date_like]
    if not value_cols:
        return None

    try:
        if "month" in columns:
            month_idx = columns.index("month")
            sorted_rows = sorted(
                rows, key=lambda r: r[month_idx] if r[month_idx] is not None else 0
            )
        else:
            sorted_rows = list(rows)

        if len(sorted_rows) < 2:
            return None

        trends = []
        for col in value_cols[:3]:
            if col not in columns:
                continue
            col_idx = columns.index(col)

            first_vals = [
                r[col_idx] for r in sorted_rows[:2]
                if isinstance(r[col_idx], (int, float))
            ]
            last_vals = [
                r[col_idx] for r in sorted_rows[-2:]
                if isinstance(r[col_idx], (int, float))
            ]

            if first_vals and last_vals:
                first_avg = sum(first_vals) / len(first_vals)
                last_avg = sum(last_vals) / len(last_vals)
                if first_avg != 0:
                    change_pct = ((last_avg - first_avg) / first_avg) * 100
                    if abs(change_pct) >= 10:
                        direction = "increased" if change_pct > 0 else "dropped"
                        drug_display = col.replace("_sales", "").replace("_", " ")
                        trends.append(
                            f"{drug_display} sales {direction} "
                            f"{abs(change_pct):.0f}% from {first_avg:.1f} "
                            f"to {last_avg:.1f} units"
                        )

        if trends:
            return " | ".join(trends)
    except Exception as exc:
        logger.debug("Trend detection skipped: %s", exc)
    return None


class Orchestrator:

    def __init__(self):
        self.router = QueryRouter()
        self.sql_engine = get_sql_engine()
        self.rag_engine = RAGEngine()
        self.llm_client = OpenAI(api_key=settings.openai_api_key)
        self.memory = ConversationMemory(max_turns=settings.max_conversation_turns)
        self.audit_logger = AuditLogger(settings.audit_dir)
        self.last_step_timings: dict[str, float] = {}
        self._last_session_id: str = ""
        self._memory_lock = threading.Lock()

    def _execute_with_fallback(
        self, route: RouteDecision, question: str
    ) -> tuple[Optional[SQLResult], Optional[RAGResult], bool, str]:
        q = route.refined_question or question
        sql_sub = rag_sub = q

        if route.route == RouteType.HYBRID:
            sql_sub, rag_sub = self.router.get_hybrid_subqueries(question)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_sql = pool.submit(self.sql_engine.execute, sql_sub)
            f_rag = pool.submit(self.rag_engine.search, rag_sub)
            for _ in as_completed([f_sql, f_rag]):
                pass

        try:
            sql_result = f_sql.result()
        except Exception as e:
            logger.error("SQL execution failed: %s", e)
            sql_result = SQLResult(
                sql_generated="", rows=[], columns=[],
                success=False, error=str(e),
            )
        try:
            rag_result = f_rag.result()
        except Exception as e:
            logger.error("RAG search failed: %s", e)
            rag_result = RAGResult(
                query=rag_sub, hits=[], found=False, total_hits=0,
            )

        fallback_used = False
        fallback_reason = ""

        if route.route == RouteType.SQL and (
            not sql_result.success or sql_result.row_count == 0
        ):
            fallback_used = True
            fallback_reason = (
                f"SQL failed. "
                f"RAG fallback {'OK' if rag_result.found else 'failed'}."
            )
        elif route.route == RouteType.RAG and not rag_result.found:
            fallback_used = True
            fallback_reason = (
                f"RAG failed. "
                f"SQL fallback {'OK' if sql_result.success and sql_result.rows else 'failed'}."
            )
        elif route.route == RouteType.HYBRID:
            if not sql_result.success or sql_result.row_count == 0:
                fallback_used = True
                fallback_reason = "SQL portion of hybrid returned no results."
            if not rag_result.found:
                fallback_reason += " RAG portion also returned no results."
                fallback_used = True

        return sql_result, rag_result, fallback_used, fallback_reason

    def _build_context(
        self,
        sql_result: Optional[SQLResult],
        rag_result: Optional[RAGResult],
        trend_detected: Optional[str] = None,
    ) -> str:
        parts: list[str] = []

        if sql_result and sql_result.success and sql_result.rows:
            parts.append("=== SALES DATA (SQL Results) ===")
            parts.append(f"SQL: {sql_result.sql_generated}")
            for row in sql_result.rows[:10]:
                parts.append(str(dict(zip(sql_result.columns, row))))
            if sql_result.row_count > 10:
                parts.append(
                    f"... and {sql_result.row_count - 10} more rows"
                )
            if trend_detected:
                parts.append(f"TREND: {trend_detected}")
        elif sql_result and sql_result.success and sql_result.row_count == 0:
            parts.append(
                "=== SALES DATA === SQL query returned zero rows. "
                "The drug or data requested does NOT exist in the database. "
                "Do NOT invent sales numbers. Be honest about this."
            )
        elif sql_result and not sql_result.success:
            parts.append(
                "=== SALES DATA === No results from sales database."
            )

        if rag_result and rag_result.found:
            parts.append("\n=== DRUG KNOWLEDGE BASE (RAG Results) ===")
            for i, hit in enumerate(rag_result.hits[:3], 1):
                drug = _extract_hit_field(hit, "drug_name")
                if not drug:
                    drug = _extract_hit_field(hit, "name")
                comp = _extract_hit_field(hit, "composition")
                uses = _extract_hit_field(hit, "uses")
                se = _extract_hit_field(hit, "side_effects")
                mfr = _extract_hit_field(hit, "manufacturer")
                parts.append(
                    f"Result {i}: {drug} | "
                    f"Composition: {comp} | Uses: {uses} | "
                    f"Side Effects: {se} | Manufacturer: {mfr}"
                )
        elif rag_result and not rag_result.found:
            parts.append(
                "\n=== DRUG KNOWLEDGE BASE === No relevant results found."
            )

        if not parts:
            parts.append(
                "NO DATA RETRIEVED FROM EITHER SOURCE. "
                "Say you could not find relevant information."
            )
        return "\n".join(parts)

    def _call_llm(self, context: str, question: str) -> str:
        user_prompt = (
            f"RETRIEVED DATA:\n{context}\n\n"
            f"CURRENT QUESTION: {question}\n\n"
            f"Answer conversationally using ONLY the data above. "
            f"Include source labels and end with a disclaimer."
        )
        try:
            response = self.llm_client.chat.completions.create(
                model=settings.answer_model,
                messages=[
                    {"role": "system", "content": PHARMA_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=600,
                timeout=20.0,
            )
            content = response.choices[0].message.content
            return (content or "").strip()
        except Exception as e:
            logger.error("LLM call failed: %s", e)
            return (
                "I'm sorry, I encountered an issue generating a response. "
                "Please try again or ask a different question."
            )

    def enrich_for_llm(
        self, question: str, conversation_context: str = ""
    ) -> dict:
        t_route_start = time.perf_counter()
        route = self.router.route(question, conversation_context)
        route_ms = (time.perf_counter() - t_route_start) * 1000

        t_data_start = time.perf_counter()
        sql, rag, fallback, _ = self._execute_with_fallback(route, question)
        data_ms = (time.perf_counter() - t_data_start) * 1000

        trend = detect_sales_trend(sql) if sql and sql.success else None
        context = self._build_context(sql, rag, trend)

        sources: list[str] = []
        if sql and sql.success and sql.rows:
            sources.append("sql_sales_db")
        if rag and rag.found:
            sources.append("chromadb_drug_kb")

        self.last_step_timings = {
            "route": route.route.value,
            "route_ms": round(route_ms, 1),
            "data_ms": round(data_ms, 1),
            "total_pipeline_ms": round(route_ms + data_ms, 1),
            "sql_rows": sql.row_count if sql and sql.success else 0,
            "rag_hits": (
                len(rag.hits) if rag and rag.found else 0
            ),
        }

        return {
            "context": context,
            "route": route,
            "sql": sql,
            "rag": rag,
            "fallback": fallback,
            "sources": sources,
            "trend": trend,
            "timings": self.last_step_timings,
        }

    def process_query(
        self, question: str, session_id: str = ""
    ) -> PipelineResult:
        t_begin = time.perf_counter()

        if settings.enable_guardrails:
            input_guard = check_input(question)
            if input_guard.blocked:
                answer = get_block_fallback(input_guard.block_reason)
                answer = ensure_disclaimer(answer)
                elapsed = (time.perf_counter() - t_begin) * 1000
                return PipelineResult(
                    question=question,
                    route=RouteDecision(
                        route=RouteType.GENERAL,
                        confidence=1.0,
                        reasoning="Input blocked by guardrails",
                    ),
                    data_sources=[],
                    final_answer=answer,
                    guardrail_result=input_guard,
                    response_time_ms=elapsed,
                    session_id=session_id,
                )

        if session_id and session_id != self._last_session_id:
            self.memory.clear()
            self._last_session_id = session_id

        conv_ctx = self.memory.get_context_string()
        route = self.router.route(question, conv_ctx)

        sql, rag, fallback_used, _ = self._execute_with_fallback(
            route, question
        )

        trend = detect_sales_trend(sql) if sql and sql.success else None
        context = self._build_context(sql, rag, trend)

        answer = self._call_llm(context, question)

        output_guard = None
        if settings.enable_guardrails:
            output_guard = check_output(answer)
            if output_guard.blocked:
                answer = get_block_fallback(
                    output_guard.block_reason
                    or "Output blocked by guardrails"
                )
            answer = ensure_disclaimer(answer)

        elapsed = (time.perf_counter() - t_begin) * 1000

        sources: list[str] = []
        if sql and sql.success and sql.rows:
            sources.append("sql_sales_db")
        if rag and rag.found:
            sources.append("chromadb_drug_kb")

        result = PipelineResult(
            question=question,
            route=route,
            data_sources=sources,
            sql_result=sql,
            rag_result=rag,
            final_answer=answer,
            guardrail_result=output_guard,
            response_time_ms=elapsed,
            session_id=session_id,
            fallback_used=fallback_used,
        )

        self._log_and_remember(result, session_id)

        return result

    def process_query_sync(
        self, question: str, session_id: str = ""
    ) -> PipelineResult:
        return self.process_query(question, session_id=session_id)

    def _log_and_remember(self, result: PipelineResult, session_id: str):
        with self._memory_lock:
            try:
                self.memory.add_user(result.question)
                self.memory.add_assistant(result.final_answer)
            except Exception as e:
                logger.warning("Memory update failed: %s", e)

        try:
            record = AuditLogger.from_pipeline_result(result, session_id)
            self.audit_logger.log_sync(record)
        except Exception as e:
            logger.warning("Audit logging failed: %s", e)

    def reset_memory(self):
        self.memory.clear()

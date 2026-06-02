from __future__ import annotations
import time
from livekit.agents.llm import LLM, LLMStream, ChatContext, ChatMessage, Tool, ToolChoice
from livekit.agents.types import APIConnectOptions, NOT_GIVEN, NotGivenOr
from app.config import settings
from app.orchestrator import Orchestrator
from app.guardrails import check_input
from app.audit import AuditLogger

DEFAULT_CONN_OPTIONS = APIConnectOptions(max_retry=3, retry_interval=2.0, timeout=10.0)


class PharmaLLM(LLM):

    def __init__(self, delegate_llm: LLM):
        super().__init__()
        self._delegate = delegate_llm
        self.orchestrator = Orchestrator()
        self.audit_logger = AuditLogger(settings.audit_dir)

    def chat(self, *, chat_ctx: ChatContext, tools=None, conn_options=DEFAULT_CONN_OPTIONS,
             parallel_tool_calls=NOT_GIVEN, tool_choice=NOT_GIVEN, extra_kwargs=NOT_GIVEN) -> LLMStream:
        t_start = time.perf_counter()

        user_msgs = [m for m in chat_ctx.messages() if m.role == "user"]
        if not user_msgs:
            return self._delegate.chat(chat_ctx=chat_ctx, tools=tools,
                conn_options=conn_options, parallel_tool_calls=parallel_tool_calls,
                tool_choice=tool_choice, extra_kwargs=extra_kwargs)

        raw = user_msgs[-1].content
        question = str(raw[0]) if isinstance(raw, list) and raw else str(raw)

        if settings.enable_guardrails:
            g = check_input(question)
            if g.blocked:
                from app.guardrails import get_block_fallback
                msg = ChatMessage(content=[get_block_fallback(g.block_reason)], role="user")
                chat_ctx.items[-1] = msg
                return self._delegate.chat(chat_ctx=chat_ctx, tools=tools,
                    conn_options=conn_options, parallel_tool_calls=parallel_tool_calls,
                    tool_choice=tool_choice, extra_kwargs=extra_kwargs)

        conv = self.orchestrator.memory.get_context_string()
        from app.drug_utils import find_drugs_in_text
        enriched_question = question
        if conv and conv != "(No previous conversation.)":
            drugs_in_memory = find_drugs_in_text(conv, threshold=70)
            drugs_in_question = find_drugs_in_text(question, threshold=70)
            if not drugs_in_question and drugs_in_memory:
                top_drug = drugs_in_memory[0][0]
                enriched_question = f"{top_drug} {question}"
        enriched = self.orchestrator.enrich_for_llm(enriched_question, conv)
        ctx = enriched["context"]

        if ctx and "NO DATA" not in ctx:
            prompt = (f"RETRIEVED DATA:\n{ctx}\n\n"
                      f"CONVERSATION HISTORY: {conv}\n\n"
                      f"CURRENT QUESTION: {enriched_question}\n\n"
                      f"Answer the question conversationally using ONLY the data above. "
                      f"Use numbers naturally, mention facts clearly. "
                      f"Speak like a helpful person on a call, not a robot reading a report. "
                      f"End with a brief medical disclaimer.")
        else:
            prompt = (f"CONVERSATION HISTORY: {conv}\n\n"
                      f"CURRENT QUESTION: {enriched_question}\n\nNo data found in databases. "
                      f"Politely say you couldn't find relevant information and offer to help with something else. "
                      f"End with a brief medical disclaimer.")

        chat_ctx.items[-1] = ChatMessage(content=[prompt], role="user")

        stream = self._delegate.chat(chat_ctx=chat_ctx, tools=tools,
            conn_options=conn_options, parallel_tool_calls=parallel_tool_calls,
            tool_choice=tool_choice, extra_kwargs=extra_kwargs)

        self.orchestrator.memory.add_user(question)
        elapsed = (time.perf_counter() - t_start) * 1000

        return _PharmaLLMStream(
            delegate=stream, llm=self._delegate,
            memory=self.orchestrator.memory, audit_logger=self.audit_logger,
            question=question, route=enriched["route"].route.value,
            data_sources=enriched["sources"], start_time_ms=elapsed,
        )

    def prewarm(self) -> None: self._delegate.prewarm()

    async def aclose(self) -> None: await self._delegate.aclose()


class _PharmaLLMStream(LLMStream):
    def __init__(self, delegate, llm, memory, audit_logger, question, route, data_sources, start_time_ms):
        super().__init__(llm=llm, chat_ctx=delegate.chat_ctx, tools=delegate.tools, conn_options=DEFAULT_CONN_OPTIONS)
        self._delegate = delegate
        self._memory = memory
        self._audit_logger = audit_logger
        self._question = question
        self._route = route
        self._data_sources = data_sources
        self._start_time_ms = start_time_ms
        self._accumulated_text = ""

    async def _run(self) -> None:
        async for chunk in self._delegate:
            if chunk.delta and chunk.delta.content:
                self._accumulated_text += chunk.delta.content
            await self._event_ch.send(chunk)
        self._log()

    def _log(self):
        answer = self._accumulated_text or "(empty response)"
        if settings.enable_guardrails:
            try:
                from app.guardrails import ensure_disclaimer
                answer = ensure_disclaimer(answer)
            except Exception:
                pass
        self._memory.add_assistant(answer)
        from app.models import AuditRecord, RouteType
        try: route_enum = RouteType(self._route)
        except ValueError: route_enum = RouteType.GENERAL
        self._audit_logger.log_sync(AuditRecord(
            question=self._question, route_used=route_enum,
            data_sources_hit=self._data_sources, final_answer=answer,
            guardrail_passed=True, response_time_ms=self._start_time_ms,
        ))

    @property
    def chat_ctx(self): return self._delegate.chat_ctx

    @property
    def fn_ctx(self): return self._delegate.tools

    @property
    def request_id(self): return getattr(self._delegate, 'request_id', '')

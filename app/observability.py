# TODO: Integrate in production.
# StepTimer / SessionMetrics defined but not wired. Use for latency dashboards.

import time
from dataclasses import dataclass, field
from typing import Optional
from contextlib import contextmanager


@dataclass
class StepMetrics:
    name: str
    started_at: float = 0.0
    ended_at: float = 0.0
    duration_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_hit: bool = False
    error: Optional[str] = None


@dataclass
class SessionMetrics:
    session_id: str = ""
    query_count: int = 0
    total_duration_ms: float = 0.0
    total_tokens: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    sql_queries: int = 0
    rag_queries: int = 0
    guardrail_blocks: int = 0
    adverse_events_detected: int = 0
    cache_hits: int = 0
    steps: list[StepMetrics] = field(default_factory=list)

    MODEL_PRICING = {
        "gpt-4o": {"prompt": 2.50, "completion": 10.00},
        "text-embedding-3-small": {"prompt": 0.02, "completion": 0.02},
        "deepgram/nova-2-medical": {"prompt": 0.0, "completion": 0.0},
        "elevenlabs/eleven_turbo_v2_5": {"prompt": 0.0, "completion": 0.0},
    }

    def add_step(self, metrics: StepMetrics):
        self.steps.append(metrics)
        self.total_tokens += metrics.total_tokens
        self.total_prompt_tokens += metrics.prompt_tokens
        self.total_completion_tokens += metrics.completion_tokens

    def estimate_cost(self, model: str = "gpt-4o") -> float:
        pricing = self.MODEL_PRICING.get(model, {"prompt": 2.50, "completion": 10.00})
        prompt_cost = (self.total_prompt_tokens / 1_000_000) * pricing["prompt"]
        completion_cost = (self.total_completion_tokens / 1_000_000) * pricing["completion"]
        self.estimated_cost_usd = round(prompt_cost + completion_cost, 6)
        return self.estimated_cost_usd

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "query_count": self.query_count,
            "total_duration_ms": self.total_duration_ms,
            "total_tokens": self.total_tokens,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "estimated_cost_usd": self.estimated_cost_usd,
            "sql_queries": self.sql_queries,
            "rag_queries": self.rag_queries,
            "guardrail_blocks": self.guardrail_blocks,
            "adverse_events_detected": self.adverse_events_detected,
            "cache_hits": self.cache_hits,
            "steps": [
                {
                    "name": s.name,
                    "duration_ms": s.duration_ms,
                    "prompt_tokens": s.prompt_tokens,
                    "completion_tokens": s.completion_tokens,
                    "cache_hit": s.cache_hit,
                    "error": s.error,
                }
                for s in self.steps
            ],
        }


class StepTimer:
    def __init__(self):
        self.steps: list[StepMetrics] = []
        self._start_time = time.perf_counter()

    @contextmanager
    def step(self, name: str, tokens_in: int = 0, tokens_out: int = 0, cache_hit: bool = False):
        metrics = StepMetrics(
            name=name,
            started_at=time.perf_counter(),
            prompt_tokens=tokens_in,
            completion_tokens=tokens_out,
            total_tokens=tokens_in + tokens_out,
            cache_hit=cache_hit,
        )
        try:
            yield metrics
        except Exception as e:
            metrics.error = str(e)
            raise
        finally:
            metrics.ended_at = time.perf_counter()
            metrics.duration_ms = (metrics.ended_at - metrics.started_at) * 1000
            self.steps.append(metrics)

    @property
    def total_ms(self) -> float:
        return (time.perf_counter() - self._start_time) * 1000

    def report(self) -> str:
        lines = [
            "─" * 50,
            "  PIPELINE STEP TIMING REPORT",
            "─" * 50,
        ]
        for s in self.steps:
            cache_str = " (CACHE HIT)" if s.cache_hit else ""
            tokens_str = f" [{s.prompt_tokens}+{s.completion_tokens}={s.total_tokens} tok]" if s.total_tokens > 0 else ""
            error_str = f" ERROR: {s.error}" if s.error else ""
            lines.append(
                f"  {s.name:20s} {s.duration_ms:8.1f}ms{tokens_str}{cache_str}{error_str}"
            )
        lines.append("─" * 50)
        lines.append(f"  {'TOTAL':20s} {self.total_ms:8.1f}ms")
        return "\n".join(lines)

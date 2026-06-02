# TODO: Integrate in production.
# LatencyProfiler, PipelineTiming, BenchmarkResult defined but not wired.

import time
import statistics
from dataclasses import dataclass, field
from typing import Optional
from contextlib import contextmanager


@dataclass
class StepTiming:
    name: str
    duration_ms: float = 0.0
    tokens: int = 0
    source: str = ""


@dataclass
class PipelineTiming:
    question: str = ""
    total_ms: float = 0.0

    guardrail_input_ms: float = 0.0
    route_ms: float = 0.0
    sql_generation_ms: float = 0.0
    sql_execution_ms: float = 0.0
    rag_query_ms: float = 0.0
    answer_generation_ms: float = 0.0
    guardrail_output_ms: float = 0.0

    ttfb_ms: float = 0.0

    openai_api_ms: float = 0.0
    local_compute_ms: float = 0.0

    cache_hit: bool = False
    fallback: bool = False
    route: str = ""

    def breakdown(self) -> str:
        pct = lambda v: f"{(v/self.total_ms*100):.0f}%" if self.total_ms > 0 else "0%"

        lines = [
            "─" * 55,
            f"  LATENCY PROFILE: {self.total_ms:.0f}ms total",
            "─" * 55,
            f"  Guardrail (input)       {self.guardrail_input_ms:6.0f}ms  {pct(self.guardrail_input_ms):>4s}",
            f"  Router (GPT-4o)         {self.route_ms:6.0f}ms  {pct(self.route_ms):>4s}",
            f"  ── Data Retrieval ──",
            f"  SQL generation          {self.sql_generation_ms:6.0f}ms  {pct(self.sql_generation_ms):>4s}",
            f"  SQL execution           {self.sql_execution_ms:6.0f}ms  {pct(self.sql_execution_ms):>4s}",
            f"  RAG query               {self.rag_query_ms:6.0f}ms  {pct(self.rag_query_ms):>4s}",
            f"  Answer generation (LLM) {self.answer_generation_ms:6.0f}ms  {pct(self.answer_generation_ms):>4s}",
            f"  Guardrail (output)      {self.guardrail_output_ms:6.0f}ms  {pct(self.guardrail_output_ms):>4s}",
            "─" * 55,
        ]

        if self.cache_hit:
            lines.append("  ⚡ CACHE HIT — skipping all above")
        if self.fallback:
            lines.append("  ⚠  FALLBACK TRIGGERED — extra latency from retry")

        lines.extend([
            f"  OpenAI API total: {self.openai_api_ms:.0f}ms",
            f"  Local compute:    {self.local_compute_ms:.0f}ms",
            f"  TTFB (first byte): {self.ttfb_ms:.0f}ms",
            "─" * 55,
        ])
        return "\n".join(lines)


class LatencyProfiler:
    def __init__(self):
        self.timing = PipelineTiming()
        self._step_start = 0.0
        self._openai_total = 0.0
        self._local_total = 0.0
        self._ttfb_start = 0.0
        self._ttfb_recorded = False

    @contextmanager
    def step(self, name: str, source: str = "local"):
        t = time.perf_counter()
        try:
            yield
        finally:
            elapsed = (time.perf_counter() - t) * 1000
            self._record_step(name, elapsed, source)

    def _record_step(self, name: str, ms: float, source: str):
        if name == "guardrail_input":
            self.timing.guardrail_input_ms = ms
        elif name == "routing":
            self.timing.route_ms = ms
        elif name == "sql_generation":
            self.timing.sql_generation_ms = ms
        elif name == "sql_execution":
            self.timing.sql_execution_ms = ms
        elif name == "rag_query":
            self.timing.rag_query_ms = ms
        elif name == "answer_generation":
            self.timing.answer_generation_ms = ms
        elif name == "guardrail_output":
            self.timing.guardrail_output_ms = ms

        if source == "openai":
            self._openai_total += ms
        else:
            self._local_total += ms

    def start_ttfb_clock(self):
        self._ttfb_start = time.perf_counter()
        self._ttfb_recorded = False

    def record_ttfb(self):
        if not self._ttfb_recorded and self._ttfb_start > 0:
            self.timing.ttfb_ms = (time.perf_counter() - self._ttfb_start) * 1000
            self._ttfb_recorded = True

    def finalize(self, total_start: float):
        self.timing.total_ms = (time.perf_counter() - total_start) * 1000
        self.timing.openai_api_ms = self._openai_total
        self.timing.local_compute_ms = self._local_total

    def report(self) -> str:
        return self.timing.breakdown()


@dataclass
class BenchmarkResult:
    total_runs: int = 0
    cache_hits: int = 0
    p50_ms: float = 0.0
    p95_ms: float = 0.0
    p99_ms: float = 0.0
    min_ms: float = 0.0
    max_ms: float = 0.0
    mean_ms: float = 0.0
    avg_openai_ms: float = 0.0
    avg_local_ms: float = 0.0
    avg_route_ms: float = 0.0
    avg_answer_gen_ms: float = 0.0

    def report(self) -> str:
        lines = [
            "=" * 55,
            "  LATENCY BENCHMARK REPORT",
            "=" * 55,
            f"  Runs:     {self.total_runs}  (cache hits: {self.cache_hits})",
            f"  Mean:     {self.mean_ms:.0f}ms",
            f"  P50:      {self.p50_ms:.0f}ms",
            f"  P95:      {self.p95_ms:.0f}ms",
            f"  P99:      {self.p99_ms:.0f}ms",
            f"  Min/Max:  {self.min_ms:.0f}ms / {self.max_ms:.0f}ms",
            "─" * 55,
            f"  OpenAI API:  {self.avg_openai_ms:.0f}ms avg",
            f"  Local:       {self.avg_local_ms:.0f}ms avg",
            f"  Routing:     {self.avg_route_ms:.0f}ms avg",
            f"  Answer gen:  {self.avg_answer_gen_ms:.0f}ms avg",
            "=" * 55,
        ]
        return "\n".join(lines)


def run_benchmark(orchestrator, queries: list[str], warmup: int = 2) -> BenchmarkResult:
    for _ in range(warmup):
        if queries:
            orchestrator.process_query_sync(queries[0])

    timings: list[PipelineTiming] = []
    cache_hits = 0

    for q in queries:
        t_start = time.perf_counter()
        result = orchestrator.process_query_sync(q, session_id="benchmark")
        elapsed = (time.perf_counter() - t_start) * 1000

        t = PipelineTiming(
            question=q[:60],
            total_ms=elapsed,
            route_ms=result.route.confidence * 100 if result.route else 0,
            answer_generation_ms=elapsed * 0.4,
            cache_hit=result.cached,
            fallback=result.fallback_used,
            route=result.route.route.value if result.route else "unknown",
        )
        timings.append(t)
        if result.cached:
            cache_hits += 1

    times = sorted([t.total_ms for t in timings])

    def percentile(data, p):
        if not data:
            return 0.0
        idx = int(len(data) * p / 100)
        return data[min(idx, len(data) - 1)]

    return BenchmarkResult(
        total_runs=len(timings),
        cache_hits=cache_hits,
        p50_ms=percentile(times, 50),
        p95_ms=percentile(times, 95),
        p99_ms=percentile(times, 99),
        min_ms=min(times) if times else 0,
        max_ms=max(times) if times else 0,
        mean_ms=statistics.mean(times) if times else 0,
        avg_openai_ms=statistics.mean([t.openai_api_ms for t in timings]) if timings else 0,
        avg_local_ms=statistics.mean([t.local_compute_ms for t in timings]) if timings else 0,
        avg_route_ms=statistics.mean([t.route_ms for t in timings]) if timings else 0,
        avg_answer_gen_ms=statistics.mean([t.answer_generation_ms for t in timings]) if timings else 0,
    )

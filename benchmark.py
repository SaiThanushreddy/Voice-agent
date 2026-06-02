import sys
import time
import statistics
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.config import settings
from app.orchestrator import Orchestrator
from app.rag_engine import get_collection
G = "\033[92m"; Y = "\033[93m"; R = "\033[91m"; M = "\033[95m"; B = "\033[1m"; X = "\033[0m"
QUERIES = [
    "What were total sales in 2014?",
    "What are ibuprofen side effects?",
    "Which drug sold the most last year?",
    "Tell me about aspirin",
    "Compare ibuprofen and aspirin sales in March",
    "What were the total sales across all drugs?",
    "What is paracetamol used for?",
    "How much diclofenac was sold in 2019?",
    "What are the side effects of cetirizine?",
    "Which month had the highest total sales?",
    "Show me the top 5 drugs by monthly sales",
    "Tell me about diazepam contraindications",
]
def main():
    print(f"\n{B}  STREAMING LATENCY BENCHMARK{X}\n")
    if not settings.openai_api_key:
        print(f"  {R}ERROR:{X} OPENAI_API_KEY not set"); sys.exit(1)
    col = get_collection()
    if col.count() == 0:
        print(f"  {Y}No ChromaDB data. Run demo.py first.{X}"); sys.exit(1)
    num_runs = 20
    if "--runs" in sys.argv:
        idx = sys.argv.index("--runs")
        if idx + 1 < len(sys.argv):
            num_runs = int(sys.argv[idx + 1])
    orch = Orchestrator()
    print("  Warming up...")
    for _ in orch.process_query_stream("total sales 2014? test warmup"):
        pass
    time.sleep(0.3)
    queries = QUERIES[:num_runs]
    ttft_times = []
    total_times = []
    routes = {"sql": 0, "rag": 0, "hybrid": 0, "general": 0}
    cache_hits = 0
    print(f"  Running {len(queries)} streaming queries...\n")
    for i, q in enumerate(queries, 1):
        ttft = None
        total = 0
        route_val = "?"
        cached = False
        for event in orch.process_query_stream(q):
            if event["type"] == "route":
                route_val = event["route"]
                routes[route_val] = routes.get(route_val, 0) + 1
            elif event["type"] == "ttft":
                ttft = event["time_ms"]
                ttft_times.append(ttft)
            elif event["type"] == "done":
                total = event["total_ms"]
                total_times.append(total)
                cached = event.get("cached", False)
                if cached:
                    cache_hits += 1
        if cached:
            print(f"  [{i:2d}/{len(queries)}] {M}    0ms{X} ⚡ cached | {q[:50]}...")
        else:
            t_color = G if ttft and ttft < 800 else Y if ttft and ttft < 1500 else R
            print(f"  [{i:2d}/{len(queries)}] {t_color}{ttft or 0:5.0f}ms{X} TTFT  "
                  f"| {route_val:7s} | {q[:50]}...")
    def pct(data, p):
        if not data: return 0.0
        s = sorted(data)
        return s[min(int(len(s) * p / 100), len(s) - 1)]
    print(f"\n{B}{'='*60}{X}")
    print(f"{B}  STREAMING LATENCY RESULTS{X}")
    print(f"{B}{'='*60}{X}")
    print(f"  Queries:    {len(queries)}  ({cache_hits} cached)")
    print(f"  Routes:     sql={routes.get('sql',0)} rag={routes.get('rag',0)} hybrid={routes.get('hybrid',0)}")
    print()
    if ttft_times:
        p50ttft = pct(ttft_times, 50)
        c = G if p50ttft < 800 else Y if p50ttft < 1500 else R
        print(f"  TTFT (time-to-first-token):")
        print(f"    P50:  {c}{p50ttft:.0f}ms{X}")
        print(f"    P95:  {pct(ttft_times, 95):.0f}ms")
        print(f"    Min:  {min(ttft_times):.0f}ms  Max: {max(ttft_times):.0f}ms")
        print()
    if total_times:
        p50t = pct(total_times, 50)
        c = G if p50t < 2000 else Y if p50t < 4000 else R
        print(f"  Total response time:")
        print(f"    P50:  {c}{p50t:.0f}ms{X}")
        print(f"    P95:  {pct(total_times, 95):.0f}ms")
        mean = statistics.mean(total_times)
        print(f"    Mean: {mean:.0f}ms  Min: {min(total_times):.0f}ms  Max: {max(total_times):.0f}ms")
    print(f"{B}{'='*60}{X}")
    if p50ttft:
        print(f"\n{B}  LATENCY ASSESSMENT{X}")
        if p50ttft < 800:
            print(f"  {G}✓ GOOD for voice{X} — P50 TTFT under 800ms")
            print(f"  Perceived latency: user sees first word in ~{p50ttft:.0f}ms")
        elif p50ttft < 1500:
            print(f"  {Y}⚠ ACCEPTABLE{X} — P50 TTFT under 1500ms")
        else:
            print(f"  {R}✗ SLOW{X} — GPT-4o API bottleneck")
            print(f"  Fix: use Azure OpenAI provisioned throughput or gpt-4o-mini")
    print()
if __name__ == "__main__":
    main()

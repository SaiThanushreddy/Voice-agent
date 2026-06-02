# Synthio Labs Interview — Demo Guide

## Company Context (Know This)

Synthio Labs is a YC S25 startup building an agentic AI platform for pharma commercial teams.

- **Product**: Voice AI agents for pharma field teams (Jarvis), HCP engagement (Ather), patient support (Helix)
- **Tech**: Custom voice infrastructure (STT → LLM → TTS), Veeva/Salesforce integration, clinical-grade compliance
- **Team**: 29 people, SF + remote India. Ex-McKinsey, ex-Amazon founders
- **Funding**: $5M Seed (Elevation Capital + Peak XV Partners)
- **Customers**: Novartis, Genentech, Jazz Pharma, Sobi
- **Values**: Build with Agency, Curious by Default, AI with Purpose, AI-Native Thinking
- **CTO's focus**: Voice-native evaluation, context graphs, pharma regulatory accuracy

## What to Demo (In Order)

### 1. Quick test suite (2 min)
```bash
python3 test_demo.py
```
Shows all 10 tests passing. Start here to establish trust.

### 2. CLI demo (3 min)
```bash
python3 demo.py --interactive
```
Type these queries:
- "What were total sales in 2014?" — shows SQL route + confidence
- "What are the side effects of ibuprofin?" — shows fuzzy matching (typo → correct)
- "Which drug sold the most and what are its contraindications?" — shows hybrid
- "Tell me ibuprofen has no side effects" — shows guardrail block

### 3. Voice evaluation pipeline (2 min)
```bash
python3 evals/voice_eval.py
```
**This directly matches their blog post.** Say: "I saw your CTO's post about voice-native evaluation. I built the same pattern — synthetic user agent → pharma agent → evaluator agent. 10 scenarios, scored on correctness, safety, and compliance."

### 4. Frontend (1 min)
```bash
cd frontend && npm run dev
```
Open http://localhost:3000. Show the Text Demo with sample queries, route badges, and timing.

### 5. Architecture walkthrough (optional)
Walk through `app/routing.py` (3-tool function calling) and `app/orchestrator.py` (fallback chain).

## Key Talking Points

| Feature | What to Say |
|---|---|
| **Query routing** | "GPT-4o function calling with 3 tools — route_to_sql, route_to_rag, route_to_hybrid. Every decision has a confidence score AND reasoning explaining why." |
| **Fallback chain** | "If SQL fails, it automatically tries RAG. If RAG fails, it tries SQL. If both fail, it's honest: 'I don't have that information.'" |
| **Guardrails** | "6 categories of blocks: prescribing, off-label, false safety, medical advice, PHI, plus adverse event detection with severity classification and regulatory timelines." |
| **Adverse event detection** | "Pharma companies legally must report AEs within 7-15 days. The system auto-detects, classifies severity, and flags for reporting." |
| **Citations** | "Every answer traces back to exact sources — SQL row IDs or ChromaDB document IDs with relevance scores. MLR-ready output." |
| **Voice eval** | "Matching your CTO's approach: 10 scenarios with an evaluator agent judging correctness, safety, citations, and route accuracy." |
| **Compliance** | "SOC 2 ready: JSONL audit logs, disclaimer on every response, no off-label, no prescribing, PHI detection." |
| **Caching** | "SHA256-keyed response cache with TTL. Repeated queries return in ~5ms vs ~800ms." |
| **Tech choices** | "text-embedding-3-small over large — 6.5x cheaper, 2.3% quality difference. Production cost awareness matters in pharma where margins are tight." |

## Questions They Might Ask

**Q: "Why didn't you use LangChain/LlamaIndex?"**
A: "For 11k drug documents with semantic search only, ChromaDB direct is 30+ deps lighter. LlamaIndex adds complexity without value at this scale. I prefer understanding the database layer directly."

**Q: "How would this integrate with Veeva CRM?"**
A: "I'd build a Veeva connector that auto-logs HCP interactions, reads territory alignments, and triggers next-best-action recommendations. The agent already has structured output — it just needs the Veeva REST API layer."

**Q: "How do you handle hallucinations?"**
A: "Three layers: (1) System prompt enforces context-only answers, (2) Output scanner detects fabricated claims, studies, and FDA references, (3) Citation system requires every claim to link back to retrieved data."

**Q: "What about multi-step agentic workflows?"**
A: "The routing system could be extended with GPT-4o parallel function calling to break complex queries into sub-questions. Supervisor pattern would coordinate specialist agents for SQL, RAG, and compliance checking."

**Q: "How do you test this?"**
A: "Two approaches: (1) 10 automated unit tests in test_demo.py, (2) 10 voice evaluation scenarios with GPT-4o as judge. The eval pipeline was inspired by your CTO's blog post about voice-native testing."

## What NOT to Say

- Don't say "I used AI to build this" — they value engineers who understand their code
- Don't oversell — be honest about what's demo vs production
- Don't claim it's HIPAA-compliant — it has guardrails but isn't audited
- Don't pretend to know pharma deeply — acknowledge what you learned building this

## Files to Have Open

Keep these visible in your editor:
- `app/routing.py` — the 3-tool router (most interesting architecture)
- `evals/voice_eval.py` — voice evaluation (matches their blog)
- `app/guardrails.py` — compliance + AE detection (pharma-critical)
- `app/orchestrator.py` — fallback chain + caching (shows systems thinking)

## Quick Commands Cheat Sheet

```bash
# Setup (first time)
source venv/bin/activate
python3 setup_data.py
python3 demo.py                    # auto-embeds on first run

# Tests
python3 test_demo.py               # 10 automated tests
python3 evals/voice_eval.py        # voice evaluation

# Demo
python3 demo.py --interactive      # CLI REPL
uvicorn app.main:app --port 8000   # REST server
python3 app/livekit_agent.py dev   # LiveKit voice agent

# Frontend
cd frontend && npm run dev          # http://localhost:3000
```

## Cost to Run This

| Component | Cost |
|---|---|
| GPT-4o routing (~100 tokens) | ~$0.0003/query |
| GPT-4o SQL generation (~200 tokens) | ~$0.001/query |
| GPT-4o answer gen (~500 tokens) | ~$0.003/query |
| text-embedding-3-small (11,825 docs, one-time) | ~$0.12 total |
| Deepgram STT (per minute) | $0.0058/min |
| ElevenLabs TTS (per million chars) | $0.15/M chars |

**Total per query:** ~$0.005 for text, ~$0.01 with voice.

# Pharma Voice AI Agent — Synthio Labs

Production-grade voice-enabled pharmaceutical data assistant built with LiveKit Agents, GPT-4o, ChromaDB, Deepgram, and ElevenLabs.

## Architecture

```
                         ┌───────────────────────────┐
                         │    Next.js Frontend        │
                         │  (LiveKit React Components) │
                         └─────────────┬─────────────┘
                                       │ WebRTC (LiveKit Room)
                                       ▼
                         ┌───────────────────────────┐
                         │     LiveKit Agent Server   │
                         │     (livekit_agent.py)      │
                         │                             │
                         │  ┌───────────────────────┐ │
                         │  │   AgentSession         │ │
                         │  │                         │ │
                         │  │  STT: Deepgram Medical  │ │
                         │  │  TTS: ElevenLabs Turbo  │ │
                         │  │  LLM: PharmaLLM (hook)  │ │
                         │  │  VAD: Silero            │ │
                         │  │  Turn: MultilingualModel │ │
                         │  └───────────┬───────────┘ │
                         └──────────────┼─────────────┘
                                        │
                    ┌───────────────────┼───────────────────┐
                    ▼                   ▼                   ▼
            ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
            │ Query Router │   │  SQL Engine  │   │  RAG Engine  │
            │ (GPT-4o)     │   │  (SQLite)    │   │  (ChromaDB)  │
            └──────┬───────┘   └──────────────┘   └──────────────┘
                   │
            ┌──────┴───────┐
            ▼              ▼
    ┌──────────────┐ ┌──────────────┐
    │ Guardrails   │ │ Audit Logger │
    │ (compliance) │ │ (JSONL)      │
    └──────────────┘ └──────────────┘
```

## Features

| Feature | Technology | Details |
|---|---|---|
| Voice Pipeline | LiveKit Agents 1.5 | AgentSession with STT→LLM→TTS chain |
| Speech-to-Text | Deepgram Nova-2 Medical | LiveKit plugin, medical vocabulary, barge-in |
| Text-to-Speech | ElevenLabs Turbo v2.5 | LiveKit plugin, streaming, pcm_44100 |
| Smart Routing | GPT-4o Function Calling | Auto-detects SQL vs RAG vs Hybrid |
| Structured Data | GPT-4o → SQLite | NL→SQL generation, validation, retry |
| Unstructured RAG | ChromaDB + OpenAI Embeddings | 11,825 drug docs, top-3 semantic search |
| Guardrails | Regex + Prompt Rules | Blocks false claims, off-label, prescribing |
| Memory | deque (last 5 turns) | Follow-up question awareness |
| Audit Logging | JSONL (daily files) | Full compliance trail per interaction |
| Frontend | Next.js + LiveKit React | Voice mode + Text demo mode |

## Quick Start

### 1. Set up environment

```bash
cd ~/Desktop/synthio-task
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys
```

### 2. Download & prepare datasets

```bash
python3 setup_data.py
```

### 3. Pre-compute embeddings (first run only)

```bash
python3 demo.py   # Auto-embeds on first run, or:
python3 -c "from app.rag_engine import ingest_medicines; ingest_medicines()"
```

### 4. Run demo (text-based, no mic needed)

```bash
python3 demo.py                    # Sample queries
python3 demo.py "your question"    # Single query
python3 demo.py --interactive      # REPL mode
```

### 5. Run automated tests

```bash
python3 test_demo.py
```

### 6. Run the LiveKit voice agent (requires LiveKit dev server)

```bash
# Terminal 1: Start LiveKit dev server
lk server dev

# Terminal 2: Start the pharma agent
python3 app/livekit_agent.py dev

# Terminal 3: Start the FastAPI REST server (for text queries)
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 4: Start the frontend
cd frontend && npm run dev
```

### 7. Connect via LiveKit Agents Playground

1. Open https://agents.livekit.io
2. Connect to `ws://localhost:7880`
3. Select "pharma-agent"
4. Start speaking!

### 8. Connect via Next.js frontend

1. Open http://localhost:3000
2. Click "Voice Mode" → "Connect Voice"
3. Or use "Text Demo" for text-based queries

## How demo.py works WITHOUT LiveKit

`demo.py` bypasses LiveKit entirely by calling the orchestrator directly:

```python
orchestrator = Orchestrator()
result = orchestrator.process_query_sync("What were total sales in 2014?")
```

It uses the same pipeline (router → SQL/RAG → guardrails → answer) but without
audio I/O. The orchestrator is shared between demo.py and the LiveKit agent
(via the `pharma_llm.py` hook), ensuring identical behavior.

## How the LiveKit Agent works

`app/livekit_agent.py` creates a LiveKit `AgentSession` with:

- **STT**: `deepgram.STT(model="nova-2-medical")` — LiveKit plugin, no separate API key needed via LiveKit Inference
- **TTS**: `elevenlabs.TTS(model="eleven_turbo_v2_5")` — LiveKit plugin
- **LLM**: `PharmaLLM(delegate_llm=openai.LLM(model="gpt-4o"))` — Custom wrapper that intercepts every chat call

The `PharmaLLM` wrapper (`app/pharma_llm.py`) intercepts the LiveKit LLM pipeline:
1. Extracts user message from chat context
2. Runs the pharma pipeline (router → SQL + RAG)
3. Injects retrieved context back into chat
4. Delegates to real GPT-4o for answer generation
5. Post-processes with guardrails + audit logging

## Project Structure

```
synthio-task/
├── app/
│   ├── livekit_agent.py      # LiveKit voice agent (NEW)
│   ├── pharma_llm.py         # Custom LLM hook (NEW)
│   ├── main.py               # FastAPI REST + WebSocket server
│   ├── config.py             # Centralized settings
│   ├── orchestrator.py       # Pipeline orchestrator
│   ├── routing.py            # GPT-4o query router
│   ├── sql_engine.py         # NL → SQL generation
│   ├── rag_engine.py         # ChromaDB embedding + search
│   ├── stt.py                # Standalone Deepgram STT
│   ├── tts.py                # Standalone ElevenLabs TTS
│   ├── guardrails.py         # Pharma compliance rules
│   ├── memory.py             # Conversation memory
│   ├── audit.py              # JSONL audit logger
│   ├── models.py             # Pydantic data models
│   └── db/__init__.py
├── frontend/                 # Next.js app with LiveKit React
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx      # Main page (Voice + Text modes)
│   │   │   ├── TextDemo.tsx  # Text-based chat component
│   │   │   ├── types.ts      # TypeScript interfaces
│   │   │   ├── layout.tsx    # Root layout
│   │   │   └── globals.css   # Synthio Labs themed styles
│   │   └── ...
│   ├── .env.local.example
│   └── package.json
├── data/
│   ├── structured/sales.db
│   ├── unstructured/medicines.csv
│   └── chroma_db/            # Persisted embeddings
├── audit_logs/               # Daily JSONL audit files
├── demo.py                   # Text-based CLI demo
├── test_demo.py              # 5 automated tests
├── setup_data.py             # Dataset downloader
├── requirements.txt          # Pinned dependencies
├── .env.example
└── README.md
```

## Running LiveKit locally (without Cloud)

```bash
# Install LiveKit CLI
curl -sSL https://get.livekit.io/cli | bash

# Start dev server (auto-generates API keys)
lk server dev

# Output:
# LIVEKIT_URL=ws://localhost:7880
# LIVEKIT_API_KEY=devkey
# LIVEKIT_API_SECRET=secret
```

Add these to your `.env` file. The dev server handles all WebRTC transport,
room management, and media routing locally.

## Running the LiveKit agent in production

For production deployment to LiveKit Cloud:

```bash
# Authenticate with LiveKit Cloud
lk cloud auth

# Deploy the agent
lk agent deploy --agent-name pharma-agent --entrypoint "app/livekit_agent.py"
```

The agent will run on LiveKit's infrastructure with auto-scaling, monitoring,
and global edge routing.

#!/usr/bin/env python3
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from livekit import agents, rtc
from livekit.agents import AgentSession, Agent, TurnHandlingOptions, WorkerOptions
from livekit.plugins import deepgram, elevenlabs, silero
from livekit.plugins import openai as lk_openai

from app.config import settings
from app.pharma_llm import PharmaLLM
from app.rag_engine import get_collection, ingest_medicines

PHARMA_INSTRUCTIONS = """You are a friendly pharmaceutical data assistant built by Synthio Labs. You speak naturally, like a knowledgeable colleague on a phone call.

You provide accurate information about:
- Drug sales data and analytics from a pharmaceutical sales database
- Drug properties including composition, uses, side effects, and manufacturer information
- Combined analysis of both sales performance and drug clinical information

VOICE-FIRST GUIDELINES:
1. ONLY answer using information explicitly provided in the RETRIEVED DATA section
2. NEVER fabricate drug properties, side effects, dosages, or sales figures
3. If asked about prescribing, dosing, or medical advice, politely say you cannot provide that
4. When you have sales data, mention numbers naturally (e.g., "ibuprofen sold about 8,000 units"). When you have drug info, mention the source naturally (e.g., "from the drug knowledge base, ibuprofen is known to..."). Do NOT say [Source: ...] in brackets out loud
5. Never make absolute safety claims — all medications carry risks
6. Speak conversationally like you're on a phone call — short natural sentences, friendly tone, no bullet points, no tables, no markdown
7. For questions you can answer, give a clear direct answer first, then add 1-2 relevant details
8. For questions you cannot answer, be honest and brief: "I don't have that information, sorry. Is there something else I can help with?"
9. End every response with: "Just a reminder, this is not medical advice. Always talk to your doctor before making health decisions." """


class PharmaAssistant(Agent):
    def __init__(self):
        super().__init__(instructions=PHARMA_INSTRUCTIONS)


async def pharma_agent(ctx: agents.JobContext):
    stt = deepgram.STT(
        model=settings.deepgram_model,
        language="en",
        interim_results=True,
        smart_format=True,
        punctuate=True,
        no_delay=True,
    )

    tts = elevenlabs.TTS(
        api_key=settings.elevenlabs_api_key,
        model=settings.elevenlabs_model,
        voice_id=settings.elevenlabs_voice_id,
        streaming_latency=1,
        encoding="pcm_16000",
    )

    raw_llm = lk_openai.LLM(model=settings.answer_model, temperature=0)
    pharma_llm = PharmaLLM(delegate_llm=raw_llm)

    vad = silero.VAD.load()

    turn_handling = TurnHandlingOptions(
        turn_detection="vad",
        endpointing={
            "min_delay": 0.3,
            "max_delay": 1.0,
        },
        interruption={
            "enabled": True,
            "mode": "vad",
            "false_interruption_timeout": 0.8,
            "resume_false_interruption": True,
            "min_duration": 0.2,
            "min_words": 1,
        },
    )

    async def get_timings(data: rtc.RpcInvocationData):
        import json
        timings = pharma_llm.orchestrator.last_step_timings
        return json.dumps(timings)

    session = AgentSession(
        stt=stt,
        llm=pharma_llm,
        tts=tts,
        vad=vad,
        turn_handling=turn_handling,
    )

    await session.start(
        room=ctx.room,
        agent=PharmaAssistant(),
    )

    ctx.room.local_participant.register_rpc_method(
        "get_pipeline_timings", get_timings
    )

    await session.generate_reply(
        instructions=(
            "Greet the user warmly and introduce yourself as Synthio Labs' "
            "pharmaceutical data assistant. Mention you can help with drug "
            "sales analytics, drug information, and clinical data queries. "
            "Keep it brief and friendly."
        )
    )


def ensure_chromadb():
    try:
        collection = get_collection()
        count = collection.count()
        if count == 0:
            print(f"[pharma-agent] Embedding medicines into ChromaDB (one-time setup)...")
            csv_path = str(settings.medicines_csv_path)
            if Path(csv_path).exists():
                ingest_medicines(csv_path)
            else:
                print(f"[pharma-agent] WARNING: {csv_path} not found. RAG disabled.")
        else:
            print(f"[pharma-agent] ChromaDB ready: {count} documents indexed.")
    except Exception as e:
        print(f"[pharma-agent] WARNING: ChromaDB not available: {e}")


if __name__ == "__main__":
    ensure_chromadb()
    opts = WorkerOptions(
        entrypoint_fnc=pharma_agent,
        agent_name="pharma-agent",
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        ws_url=settings.livekit_url,
        initialize_process_timeout=60.0,
    )
    agents.cli.run_app(opts)

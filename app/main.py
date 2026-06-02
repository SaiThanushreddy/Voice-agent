import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    issues = []
    if not settings.openai_api_key:
        issues.append("OPENAI_API_KEY not set")
    if not settings.deepgram_api_key:
        issues.append("DEEPGRAM_API_KEY not set (STT disabled)")
    if not settings.elevenlabs_api_key:
        issues.append("ELEVENLABS_API_KEY not set (TTS disabled)")
    if issues:
        print("WARNING: Some API keys are missing:")
        for issue in issues:
            print(f"  - {issue}")
    else:
        print("All API keys configured. Ready.")
    print(f"Server starting on {settings.host}:{settings.port}")
    yield


app = FastAPI(
    title="Pharma Voice AI Agent",
    description="Voice-enabled pharmaceutical data assistant with SQL + RAG",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "pharma-voice-agent"}


@app.get("/query/voice-token")
async def voice_token():
    url = settings.livekit_url
    api_key = settings.livekit_api_key
    api_secret = settings.livekit_api_secret
    room = f"pharma-{uuid.uuid4().hex[:6]}"

    if not (api_key and api_secret and url):
        return {"url": url, "token": "", "room": room}

    try:
        from livekit.api import AccessToken, VideoGrants, RoomConfiguration, RoomAgentDispatch
        token = (AccessToken(api_key, api_secret)
            .with_identity(f"user-{uuid.uuid4().hex[:4]}")
            .with_name("Pharma User")
            .with_grants(VideoGrants(room_join=True, room=room,
                                     can_publish=True, can_subscribe=True))
            .with_room_config(RoomConfiguration(
                agents=[RoomAgentDispatch(agent_name="pharma-agent",
                                          metadata='{"source":"frontend"}')],
            ))
            .to_jwt())
        return {"url": url, "token": token, "room": room, "agent": "pharma-agent"}
    except Exception as e:
        return {"url": url, "token": "", "room": room, "error": str(e)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False, log_level="info")

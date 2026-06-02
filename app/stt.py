import json
import asyncio
import websockets
from typing import AsyncGenerator, Optional
from app.config import settings


DEEPGRAM_WS_URL = "wss://api.deepgram.com/v1/listen"

DEEPGRAM_PARAMS = {
    "model": "nova-2-medical",
    "language": "en",
    "interim_results": "true",
    "utterance_end": "true",
    "endpointing": "500",
    "smart_format": "true",
    "punctuate": "true",
    "numerals": "true",
    "filler_words": "false",
    "no_delay": "true",
    "encoding": "linear16",
    "sample_rate": "16000",
    "channels": "1",
}


PHARMA_KEYTERMS = [
    "diclofenac", "ibuprofen", "aspirin", "paracetamol", "acetaminophen",
    "diazepam", "salbutamol", "cetirizine", "anti-inflammatory", "analgesic",
    "anxiolytic", "antihistamine", "side effects", "contraindications",
    "pharmacokinetics", "bioavailability", "therapeutic", "prophylaxis",
    "statins", "metformin", "insulin", "hypertension", "anticoagulant",
]


class DeepgramSTT:

    def __init__(self):
        self.api_key = settings.deepgram_api_key
        if not self.api_key:
            raise ValueError(
                "DEEPGRAM_API_KEY not set. Set it in .env or environment variables."
            )

    def _build_url(self) -> str:
        params = "&".join(f"{k}={v}" for k, v in DEEPGRAM_PARAMS.items())
        return f"{DEEPGRAM_WS_URL}?{params}"

    async def stream(
        self, audio_chunks: AsyncGenerator[bytes, None]
    ) -> AsyncGenerator[dict, None]:
        url = self._build_url()
        headers = {"Authorization": f"Token {self.api_key}"}

        async with websockets.connect(url, extra_headers=headers) as ws:
            async for chunk in audio_chunks:
                await ws.send(chunk)

            await ws.send(json.dumps({"type": "CloseStream"}))

            async for message in ws:
                data = json.loads(message)
                if data.get("type") == "Results":
                    channel = data.get("channel", {})
                    alternatives = channel.get("alternatives", [])
                    if alternatives:
                        transcript = alternatives[0].get("transcript", "")
                        is_final = data.get("is_final", False)
                        confidence = alternatives[0].get("confidence", 0.0)
                        yield {
                            "type": "transcript",
                            "text": transcript,
                            "confidence": confidence,
                            "is_final": is_final,
                        }

    async def transcribe(self, audio_buffer: bytes) -> dict:
        import httpx
        url = self._build_url().replace("wss://", "https://").replace("v1/listen", "v1/listen")
        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "audio/linear16",
        }
        params = DEEPGRAM_PARAMS.copy()
        params.pop("interim_results", None)
        params.pop("no_delay", None)

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.deepgram.com/v1/listen",
                content=audio_buffer,
                headers=headers,
                params=params,
            )
            data = response.json()
            channel = data.get("results", {}).get("channels", [{}])[0]
            alternatives = channel.get("alternatives", [])
            if alternatives:
                return {
                    "type": "transcript",
                    "text": alternatives[0].get("transcript", ""),
                    "confidence": alternatives[0].get("confidence", 0.0),
                    "is_final": True,
                }
            return {
                "type": "transcript",
                "text": "",
                "confidence": 0.0,
                "is_final": True,
            }

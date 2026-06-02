import re
import asyncio
import time
from typing import AsyncGenerator, Optional
from elevenlabs.client import AsyncElevenLabs
from app.config import settings


SENTENCE_BOUNDARY = re.compile(r"[.!?;:\n]\s*$")
COMMA_BOUNDARY = re.compile(r"[;,]\s")


class StreamingTTS:

    def __init__(self):
        self.api_key = settings.elevenlabs_api_key
        if not self.api_key:
            raise ValueError(
                "ELEVENLABS_API_KEY not set. Set it in .env or environment variables."
            )
        self.client = AsyncElevenLabs(api_key=self.api_key)
        self.voice_id = settings.elevenlabs_voice_id
        self.model_id = settings.elevenlabs_model

        self._current_speak_task: Optional[asyncio.Task] = None

    async def speak(self, text: str) -> bytes:
        audio_stream = self.client.text_to_speech.stream(
            text=text,
            voice_id=self.voice_id,
            model_id=self.model_id,
            output_format=settings.tts_output_format,
            optimize_streaming_latency=settings.tts_streaming_latency,
        )

        chunks = []
        async for chunk in audio_stream:
            if isinstance(chunk, bytes):
                chunks.append(chunk)

        return b"".join(chunks)

    async def speak_in_chunks(self, text: str) -> AsyncGenerator[bytes, None]:
        audio_stream = self.client.text_to_speech.stream(
            text=text,
            voice_id=self.voice_id,
            model_id=self.model_id,
            output_format=settings.tts_output_format,
            optimize_streaming_latency=settings.tts_streaming_latency,
        )

        async for chunk in audio_stream:
            if isinstance(chunk, bytes):
                yield chunk

    async def stream_sentences(
        self, text_generator: AsyncGenerator[str, None], max_buffer_ms: int = 500
    ) -> AsyncGenerator[bytes, None]:
        buffer = ""
        last_flush = time.time()

        async for text_chunk in text_generator:
            buffer += text_chunk
            now = time.time()

            should_flush = False

            if SENTENCE_BOUNDARY.search(buffer):
                should_flush = True
            elif (now - last_flush) * 1000 > max_buffer_ms:
                comma_match = COMMA_BOUNDARY.search(buffer)
                if comma_match:
                    flush_text = buffer[: comma_match.end()].strip()
                    buffer = buffer[comma_match.end():].strip()
                    if flush_text:
                        async for audio in self.speak_in_chunks(flush_text):
                            yield audio
                    last_flush = now
                    continue
                else:
                    should_flush = True

            if should_flush and buffer.strip():
                flush_text = buffer.strip()
                buffer = ""
                last_flush = now
                async for audio in self.speak_in_chunks(flush_text):
                    yield audio

        if buffer.strip():
            async for audio in self.speak_in_chunks(buffer.strip()):
                yield audio

    async def stream_full_text(self, text: str) -> AsyncGenerator[bytes, None]:
        sentences = re.split(r"(?<=[.!?;:\n])\s+", text)
        for sentence in sentences:
            if sentence.strip():
                async for audio in self.speak_in_chunks(sentence.strip()):
                    yield audio
                await asyncio.sleep(0.05)

    def interrupt(self):
        if self._current_speak_task and not self._current_speak_task.done():
            self._current_speak_task.cancel()
            self._current_speak_task = None

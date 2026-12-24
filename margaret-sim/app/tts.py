"""Turn spoken lines into MP3 audio with Edge TTS."""

from __future__ import annotations

import io

import edge_tts

MARGARET_VOICE = "en-GB-HollieNeural"
TRAINER_VOICE = "en-GB-OliverNeural"


async def synthesize(text: str, *, speaker: str = "margaret") -> bytes:
    voice = TRAINER_VOICE if speaker == "trainer" else MARGARET_VOICE
    rate = "-18%" if speaker == "margaret" else "-4%"
    pitch = "-6Hz" if speaker == "margaret" else "+0Hz"
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    buffer = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buffer.write(chunk["data"])
    audio = buffer.getvalue()
    if not audio:
        raise RuntimeError("TTS produced no audio")
    return audio

from __future__ import annotations

import asyncio
import base64
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

_api_key: str | None = None
_pa_voice_id: str | None = None
_narrator_voice_id: str | None = None

_audio_cache: dict[str, dict[str, Any]] = {}

PA_PHRASES: list[str] = [
    "Attention all spectators. An emergency has been detected. Please proceed to the nearest exit immediately.",
    "Attention. A fire has been reported in the stadium. Please remain calm and follow the illuminated exit signs.",
    "This exit has been blocked. Please reroute to the nearest available exit.",
    "The evacuation is now complete. All sections have been cleared. Thank you for your cooperation.",
    "Attention. Emergency responders are redirecting foot traffic. Please follow their instructions.",
    "Warning. High congestion detected. Please use alternate exits to avoid delays.",
]


def init_elevenlabs() -> None:
    """Load config from env. Call once at startup."""
    global _api_key, _pa_voice_id, _narrator_voice_id
    _api_key = os.getenv("ELEVENLABS_API_KEY")
    _pa_voice_id = os.getenv("ELEVENLABS_PA_VOICE_ID", "pNInz6obpgDQGcFmaJgB")
    _narrator_voice_id = os.getenv("ELEVENLABS_NARRATOR_VOICE_ID", "EXAVITQu4vr4xnSDxMaL")
    if _api_key:
        logger.info("ElevenLabs initialized (PA=%s, Narrator=%s)", _pa_voice_id, _narrator_voice_id)
    else:
        logger.warning("ELEVENLABS_API_KEY not set — voice disabled, using mock audio")


async def pregenerate_pa_cache() -> None:
    """Pre-generate common PA phrases at startup for zero-latency demo playback."""
    logger.info("Pre-generating %d PA phrases...", len(PA_PHRASES))
    for phrase in PA_PHRASES:
        try:
            result = await generate_announcement(phrase, voice="pa")
            _audio_cache[phrase] = result
        except Exception as exc:
            logger.warning("Failed to pre-generate phrase: %s — %s", phrase[:40], exc)
        await asyncio.sleep(0.3)
    logger.info("PA cache ready: %d/%d phrases cached", len(_audio_cache), len(PA_PHRASES))


def get_cached_announcement(text: str) -> dict[str, Any] | None:
    """Return a pre-generated announcement if available."""
    return _audio_cache.get(text)


async def generate_announcement(text: str, voice: str = "pa") -> dict[str, Any]:
    """
    Generate a PA or narrator announcement via ElevenLabs TTS.

    Returns {"base64": "...", "text": "...", "mock": bool} suitable for
    broadcasting via the audio_chunk WebSocket message. Falls back to mock
    audio when ELEVENLABS_API_KEY is not set or the API call fails.
    """
    cached = _audio_cache.get(text)
    if cached:
        logger.info("generate_announcement [cache hit]: %s", text[:60])
        return cached

    voice_id = _pa_voice_id if voice == "pa" else _narrator_voice_id
    logger.info("generate_announcement [%s/%s]: %s", voice, voice_id, text[:80])

    if _api_key:
        try:
            return await _call_elevenlabs(text, voice_id)
        except Exception as exc:
            logger.warning("ElevenLabs API unavailable, using mock audio: %s", exc)

    mock_bytes = f"[MOCK AUDIO: {text}]".encode("utf-8")
    return {
        "base64": base64.b64encode(mock_bytes).decode("ascii"),
        "text": text,
        "mock": True,
    }


async def _call_elevenlabs(text: str, voice_id: str | None) -> dict[str, Any]:
    """Real ElevenLabs TTS call. Streams audio and returns base64-encoded result."""
    from elevenlabs.client import AsyncElevenLabs

    client = AsyncElevenLabs(api_key=_api_key)
    chunks: list[bytes] = []
    async for chunk in client.text_to_speech.convert(
        voice_id=voice_id or "pNInz6obpgDQGcFmaJgB",
        text=text,
        model_id="eleven_turbo_v2_5",
    ):
        chunks.append(chunk)

    audio_bytes = b"".join(chunks)
    return {
        "base64": base64.b64encode(audio_bytes).decode("ascii"),
        "text": text,
        "mock": False,
    }

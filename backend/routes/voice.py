from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from services.elevenlabs import generate_announcement
from routes.simulation import broadcast_event

logger = logging.getLogger(__name__)

router = APIRouter(tags=["voice"])


class AnnounceRequest(BaseModel):
    text: str
    voice: str = "pa"
    broadcast: bool = True


@router.post("/announce")
async def announce(body: AnnounceRequest) -> dict[str, Any]:
    audio = await generate_announcement(body.text, voice=body.voice)
    if body.broadcast:
        await broadcast_event("audio_chunk", audio)
    return {"ok": True, "text": audio["text"], "audioLength": len(audio["base64"])}

"""FastAPI server for the Margaret voice prototype."""

from __future__ import annotations

import base64
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.engine import (
    DISTRESS_REPLY,
    OPENING_LINE,
    Turn,
    classify_tone,
    create_session,
    detect_student_distress,
    generate_feedback,
    generate_margaret_reply,
    get_session,
    ollama_chat,
    session_public_state,
    update_observations,
)
from app.llm import config_from_payload
from app.tts import synthesize

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"

app = FastAPI(title="Margaret practice conversation")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
async def warmup_model() -> None:
    try:
        await ollama_chat(
            [{"role": "user", "content": "Reply with the word ready."}],
            temperature=0.0,
            num_predict=4,
        )
    except Exception:
        pass


class LLMSettings(BaseModel):
    provider: str = "ollama"
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None


class StartRequest(BaseModel):
    llm: LLMSettings | None = None


class TurnRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    llm: LLMSettings | None = None


class EndRequest(BaseModel):
    llm: LLMSettings | None = None


def apply_llm(session, settings: LLMSettings | None) -> None:
    if settings is None:
        return
    session.llm = config_from_payload(settings.model_dump())


async def audio_payload(text: str, speaker: str) -> str | None:
    try:
        audio = await synthesize(text, speaker=speaker)
    except Exception:
        return None
    return base64.b64encode(audio).decode("ascii")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/session/start")
async def start_session(body: StartRequest | None = None) -> dict:
    session = create_session()
    apply_llm(session, body.llm if body else None)
    return {
        "session": session_public_state(session),
        "reply": OPENING_LINE,
        "speaker": "margaret",
        "audio_base64": await audio_payload(OPENING_LINE, "margaret"),
    }


@app.post("/api/session/{session_id}/turn")
async def take_turn(session_id: str, body: TurnRequest) -> dict:
    try:
        session = get_session(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc

    if session.ended or session.paused_for_distress:
        raise HTTPException(status_code=409, detail="This session is no longer active")

    apply_llm(session, body.llm)
    student_text = body.text.strip()
    if detect_student_distress(student_text):
        session.turns.append(Turn(role="student", text=student_text, tone="distress"))
        session.turns.append(Turn(role="trainer", text=DISTRESS_REPLY))
        session.paused_for_distress = True
        session.ended = True
        return {
            "session": session_public_state(session),
            "reply": DISTRESS_REPLY,
            "speaker": "trainer",
            "paused_for_distress": True,
            "audio_base64": await audio_payload(DISTRESS_REPLY, "trainer"),
        }

    tone = classify_tone(student_text)
    update_observations(session, student_text, tone)
    session.turns.append(Turn(role="student", text=student_text, tone=tone))
    reply = await generate_margaret_reply(session, student_text, tone)
    session.turns.append(Turn(role="margaret", text=reply))
    return {
        "session": session_public_state(session),
        "reply": reply,
        "speaker": "margaret",
        "tone": tone,
        "paused_for_distress": False,
        "audio_base64": await audio_payload(reply, "margaret"),
    }


@app.post("/api/session/{session_id}/end")
async def end_session(session_id: str, body: EndRequest | None = None) -> dict:
    try:
        session = get_session(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    apply_llm(session, body.llm if body else None)

    if session.paused_for_distress:
        session.feedback = {
            "communication": "The session paused because you sounded distressed. Please speak with your trainer.",
            "consent": "Practice can wait. Your wellbeing comes first.",
            "dignity": "Asking for support is the right step. A trainer can help you decide what to do next.",
        }
    elif session.feedback is None:
        session.feedback = await generate_feedback(session)
    session.ended = True
    return {"session": session_public_state(session), "feedback": session.feedback}

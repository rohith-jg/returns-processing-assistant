"""FastAPI backend for the returns-assistant chat UI.

Serves the static frontend and a single /api/chat endpoint that accepts a
text message plus optional image attachments (multipart form) and forwards
them to a per-session ReturnsOrchestrator, identified by an httponly cookie.
Sessions live in an in-memory dict with idle-TTL eviction — enough to stop
concurrent visitors from sharing one conversation, without pulling in
external session-store infra this single-process app doesn't need yet.
"""

from __future__ import annotations

import base64
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles

from src.orchestrator import ImageAttachment, ReturnsOrchestrator

load_dotenv()

STATIC_DIR = Path(__file__).resolve().parent / "static"

SESSION_COOKIE_NAME = "brimlo_session"
SESSION_TTL_SECONDS = 2 * 60 * 60  # evict a session after 2h of inactivity

app = FastAPI(title="Brimlo Returns Assistant")

# session_id -> (orchestrator, last_active_monotonic_time)
_sessions: dict[str, tuple[ReturnsOrchestrator, float]] = {}


def _evict_stale_sessions() -> None:
    now = time.monotonic()
    stale = [
        sid
        for sid, (_, last_active) in _sessions.items()
        if now - last_active > SESSION_TTL_SECONDS
    ]
    for sid in stale:
        del _sessions[sid]


def _get_or_create_session(request: Request, response: Response) -> ReturnsOrchestrator:
    _evict_stale_sessions()

    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    entry = _sessions.get(session_id) if session_id else None

    if entry is None:
        session_id = secrets.token_urlsafe(24)
        orchestrator = ReturnsOrchestrator()
        response.set_cookie(
            SESSION_COOKIE_NAME,
            session_id,
            httponly=True,
            samesite="lax",
            max_age=SESSION_TTL_SECONDS,
        )
    else:
        orchestrator = entry[0]

    _sessions[session_id] = (orchestrator, time.monotonic())
    return orchestrator


@app.post("/api/chat")
async def chat(
    request: Request,
    response: Response,
    message: str = Form(""),
    images: list[UploadFile] = File(default=[]),
):
    orchestrator = _get_or_create_session(request, response)

    attachments: list[ImageAttachment] = []
    for image in images:
        raw = await image.read()
        if not raw:
            continue
        attachments.append(
            ImageAttachment(
                media_type=image.content_type or "image/png",
                data_b64=base64.standard_b64encode(raw).decode("ascii"),
            )
        )

    if not message.strip() and not attachments:
        response.status_code = 400
        return {"error": "empty message"}

    try:
        reply = orchestrator.send(message.strip(), images=attachments)
    except Exception as exc:  # surfaced to the UI as an error bubble
        response.status_code = 500
        return {"error": str(exc)}

    return {"reply": reply}


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

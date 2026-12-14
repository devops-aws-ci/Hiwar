"""WebSocket endpoint: /api/ws?token=<jwt>.

Server → client: domain events (see app/services/events.py).
Client → server: "ping" (keep-alive through proxies) → "pong", and
`{"type": "typing", "channel_id": N, "parent_id": M|null}`.
"""
import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from starlette.concurrency import run_in_threadpool

from app.api.deps import user_from_token
from app.db import session as db_session
from app.models import User
from app.services import events
from app.services.realtime import manager

logger = logging.getLogger(__name__)

router = APIRouter()


def _presence(user_id: int, online: bool) -> None:
    with db_session.SessionLocal() as db:
        events.presence_changed(db, user_id, online)


def _typing(user_id: int, data: dict[str, Any]) -> None:
    channel_id = data.get("channel_id")
    parent_id = data.get("parent_id")
    if not isinstance(channel_id, int) or not (parent_id is None or isinstance(parent_id, int)):
        return
    with db_session.SessionLocal() as db:
        user = db.get(User, user_id)
        if user is not None:
            events.typing(db, user, channel_id, parent_id)


async def _handle(user_id: int, text: str, websocket: WebSocket) -> None:
    if text == "ping":
        await websocket.send_text("pong")
        return
    try:
        data = json.loads(text)
    except ValueError:
        return
    if isinstance(data, dict) and data.get("type") == "typing":
        await run_in_threadpool(_typing, user_id, data)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = "") -> None:
    """Browsers cannot set headers on a WebSocket: the JWT travels as `token`."""
    with db_session.SessionLocal() as db:
        user = user_from_token(db, token)
        user_id = user.id if user else None
    if user_id is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    if await manager.connect(user_id, websocket):
        await run_in_threadpool(_presence, user_id, True)
    try:
        while True:
            await _handle(user_id, await websocket.receive_text(), websocket)
    except WebSocketDisconnect:
        pass
    finally:
        if manager.disconnect(user_id, websocket):
            await run_in_threadpool(_presence, user_id, False)

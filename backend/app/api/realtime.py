"""WebSocket endpoint: /api/ws?token=<jwt> (server → client event stream)."""
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.api.deps import user_from_token
from app.db import session as db_session
from app.services.realtime import manager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = "") -> None:
    """Browsers cannot set headers on a WebSocket: the JWT travels as `token`.

    The client may send "ping" (keep-alive through proxies) → "pong".
    """
    with db_session.SessionLocal() as db:
        user = user_from_token(db, token)
        user_id = user.id if user else None
    if user_id is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await manager.connect(user_id, websocket)
    try:
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(user_id, websocket)

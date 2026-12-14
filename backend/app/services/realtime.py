"""In-process WebSocket hub: user id → open sockets.

Routes are synchronous (run in a worker thread), sockets live on the event
loop: `publish` is thread-safe and schedules the sends on the loop captured
when the first socket connected. Single-process by design — running
several uvicorn workers needs a pub/sub bus (backlog E8-6).
"""
import asyncio
import json
import logging
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._sockets: dict[int, set[WebSocket]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, user_id: int, websocket: WebSocket) -> bool:
        """Register the socket; True when the user just came online (first socket)."""
        await websocket.accept()
        self._loop = asyncio.get_running_loop()
        first = not self._sockets.get(user_id)
        self._sockets[user_id].add(websocket)
        logger.info("WebSocket connected for user %s (%d open)", user_id, self.count())
        return first

    def disconnect(self, user_id: int, websocket: WebSocket) -> bool:
        """Forget the socket; True when it was the user's last one (now offline)."""
        sockets = self._sockets.get(user_id)
        if sockets is None or websocket not in sockets:
            return False
        sockets.discard(websocket)
        if not sockets:
            self._sockets.pop(user_id, None)
            return True
        return False

    def online_user_ids(self, user_ids: Iterable[int]) -> list[int]:
        return sorted(uid for uid in user_ids if self._sockets.get(uid))

    def count(self) -> int:
        return sum(len(s) for s in self._sockets.values())

    def is_online(self, user_id: int) -> bool:
        return bool(self._sockets.get(user_id))

    async def _send(self, user_ids: set[int], payload: str) -> None:
        for uid in user_ids:
            for ws in list(self._sockets.get(uid, ())):
                try:
                    await ws.send_text(payload)
                except Exception:  # noqa: BLE001 — a dead socket must not break the fan-out
                    self.disconnect(uid, ws)

    def publish(self, user_ids: Iterable[int], event: dict[str, Any]) -> None:
        """Fire-and-forget delivery of `event` to every socket of `user_ids`."""
        targets = {uid for uid in user_ids if uid in self._sockets}
        if not targets or self._loop is None or self._loop.is_closed():
            return
        payload = json.dumps(event, default=str, ensure_ascii=False)
        coro = self._send(targets, payload)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            running.create_task(coro)
        else:
            asyncio.run_coroutine_threadsafe(coro, self._loop)


manager = ConnectionManager()

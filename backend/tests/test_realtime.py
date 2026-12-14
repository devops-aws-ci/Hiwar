"""WebSocket: authentication and event fan-out."""
import json

import pytest
from starlette.websockets import WebSocketDisconnect


def _token(headers):
    return headers["Authorization"].split(" ", 1)[1]


def _next_event(ws, wanted: str) -> dict:
    for _ in range(10):
        event = json.loads(ws.receive_text())
        if event["type"] == wanted:
            return event
    raise AssertionError(f"event {wanted} not received")


def test_rejects_bad_token(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws?token=bad") as ws:
            ws.receive_text()


def test_ping_pong(client, auth_headers):
    with client.websocket_connect(f"/api/ws?token={_token(auth_headers)}") as ws:
        ws.send_text("ping")
        assert ws.receive_text() == "pong"


def test_message_events_reach_channel_audience(client, general, auth_headers, other_auth_headers):
    with client.websocket_connect(f"/api/ws?token={_token(other_auth_headers)}") as bob_ws:
        r = client.post(f"/api/channels/{general['id']}/messages", headers=auth_headers,
                        json={"content": "Temps réel !"})
        event = _next_event(bob_ws, "message.created")
        assert event["channel_id"] == general["id"]
        assert event["message"]["content"] == "Temps réel !"
        msg_id = r.json()["id"]

        client.post(f"/api/messages/{msg_id}/reactions", headers=auth_headers, json={"emoji": "👍"})
        assert _next_event(bob_ws, "reaction.updated")["message"]["reactions"][0]["emoji"] == "👍"

        client.post(f"/api/messages/{msg_id}/replies", headers=auth_headers, json={"content": "fil"})
        assert _next_event(bob_ws, "message.created")["message"]["parent_id"] == msg_id
        assert _next_event(bob_ws, "message.updated")["message"]["reply_count"] == 1


def test_private_channel_events_stay_private(client, workspace, auth_headers, other_auth_headers):
    secret = client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers,
                         json={"name": "secret", "kind": "private"}).json()
    with client.websocket_connect(f"/api/ws?token={_token(other_auth_headers)}") as bob_ws:
        client.post(f"/api/channels/{secret['id']}/messages", headers=auth_headers, json={"content": "chut"})
        # A later public event proves the private one was never queued for Bob.
        client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers, json={"name": "public"})
        event = json.loads(bob_ws.receive_text())
        assert event["type"] == "channel.updated"
        assert event["channel_id"] != secret["id"]

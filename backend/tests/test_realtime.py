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


def test_presence_events_and_snapshot(client, workspace, auth_headers, other_auth_headers):
    url = f"/api/workspaces/{workspace['id']}/presence"
    assert client.get(url, headers=auth_headers).json() == {"online_user_ids": []}
    with client.websocket_connect(f"/api/ws?token={_token(auth_headers)}") as alice_ws:
        alice_id = client.get("/api/auth/me", headers=auth_headers).json()["id"]
        bob_id = client.get("/api/auth/me", headers=other_auth_headers).json()["id"]
        with client.websocket_connect(f"/api/ws?token={_token(other_auth_headers)}") as bob_ws:
            event = _next_event(alice_ws, "presence.updated")
            assert event == {"type": "presence.updated", "user_id": bob_id, "online": True}
            assert client.get(url, headers=auth_headers).json()["online_user_ids"] == sorted([alice_id, bob_id])
            # A second tab does not re-announce the user.
            with client.websocket_connect(f"/api/ws?token={_token(other_auth_headers)}"):
                pass
            assert bob_id in client.get(url, headers=auth_headers).json()["online_user_ids"]
            bob_ws.send_text("ping")
            assert bob_ws.receive_text() == "pong"
        event = _next_event(alice_ws, "presence.updated")
        assert event["online"] is False and event["user_id"] == bob_id
    # Non-members cannot see the workspace presence.
    other = client.post("/api/workspaces", headers=other_auth_headers, json={"name": "Autre"}).json()
    assert client.get(f"/api/workspaces/{other['id']}/presence", headers=auth_headers).status_code in (403, 404)


def test_typing_is_relayed_to_channel_audience(client, workspace, general, auth_headers, other_auth_headers):
    secret = client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers,
                         json={"name": "secret", "kind": "private"}).json()
    with client.websocket_connect(f"/api/ws?token={_token(other_auth_headers)}") as bob_ws:
        with client.websocket_connect(f"/api/ws?token={_token(auth_headers)}") as alice_ws:
            alice_ws.send_text(json.dumps({"type": "typing", "channel_id": secret["id"], "parent_id": None}))
            alice_ws.send_text("{pas du json")
            alice_ws.send_text(json.dumps({"type": "typing", "channel_id": general["id"], "parent_id": None}))
            event = _next_event(bob_ws, "typing")
            # The private channel signal never reached Bob: the first one is #general.
            assert event["channel_id"] == general["id"]
            assert event["user"]["display_name"] == "Alice"
            # Bob is not a member of the private channel: his signal is dropped.
            bob_ws.send_text(json.dumps({"type": "typing", "channel_id": secret["id"]}))
            bob_ws.send_text(json.dumps({"type": "typing", "channel_id": general["id"]}))
            assert _next_event(alice_ws, "typing")["user"]["id"] != event["user"]["id"]

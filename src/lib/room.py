import json
from contextlib import suppress

from js import WebSocketPair  # ty: ignore[import-not-found] - Provided by the Workers runtime.
from pyodide.ffi import to_js
from workers import DurableObject, Response

from lib.log import log_error

# Open tabs one member can have in a conversation. More fall back to polling.
SOCKETS_PER_USER = 10
# Clients only send pings; messages are posted over HTTP, where they are checked.
MESSAGE_LIMIT = 256


class Room(DurableObject):
    """Durable Object that fans direct messages out to a user pair's WebSockets."""

    def __init__(self, state, env):
        super().__init__(state, env)
        self.state = state
        self.env = env

    async def fetch(self, request):
        """Accepts a WebSocket for one member of the pair, whom the Worker authenticated."""
        user_id = request.headers.get("X-Eco-User")
        if not user_id:
            return Response("Missing X-Eco-User header", status=401)
        if len(self.state.getWebSockets(user_id)) >= SOCKETS_PER_USER:
            return Response("Too many open connections", status=429)

        client, server = WebSocketPair.new().object_values()
        self.state.acceptWebSocket(server, to_js([user_id]))
        return Response(None, status=101, web_socket=client)

    async def webSocketMessage(self, ws, message):
        """Answers pings and ignores anything else."""
        try:
            if not isinstance(message, str) or len(message) > MESSAGE_LIMIT:
                ws.close(1009, "Message too large")
                return
            data = json.loads(message)
            if isinstance(data, dict) and data.get("type") == "ping":
                ws.send(json.dumps({"type": "pong"}))
        except ValueError:
            return
        except Exception as error:  # noqa: BLE001 - JavaScript WebSocket calls can raise arbitrary errors.
            log_error("socket_reply_failed", error)

    async def webSocketClose(self, ws, code, reason, wasClean):
        """Completes the closing handshake. Codes such as 1006 cannot be sent back, which is harmless."""
        with suppress(Exception):
            ws.close(code, reason)

    async def webSocketError(self, ws, error):
        """Closes the failed socket; the others stay open."""
        log_error("socket_failed")
        try:
            ws.close(1011, "WebSocket error")
        except Exception as close_error:  # noqa: BLE001 - JavaScript WebSocket calls can raise arbitrary errors.
            log_error("socket_close_failed", close_error)

    async def broadcast(self, payload: dict) -> int:
        """Sends a JSON payload to every socket in the room and returns how many were reached."""
        message = json.dumps(payload)
        reached = 0

        for ws in self.state.getWebSockets():
            try:
                ws.send(message)
                reached += 1
            except Exception as error:  # noqa: BLE001 - JavaScript WebSocket calls can raise arbitrary errors.
                log_error("socket_send_failed", error)

        return reached

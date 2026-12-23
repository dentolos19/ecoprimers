"""Cloudflare Python Worker entrypoint for the Flask application."""

from urllib.parse import urlsplit

from workers import Request, Response, WorkerEntrypoint, wsgi

from lib import compat, socket
from lib.http import SECURITY_HEADERS
from lib.room import Room
from main import app, prepare

__all__ = ["Default", "Room"]

compat.install()


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        # WSGI cannot answer a WebSocket upgrade, so conversations connect here instead of through a Flask route.
        if urlsplit(request.url).path.startswith(socket.PATH):
            return await self.connect(request)
        return await wsgi.fetch(app, request, self.env)

    async def connect(self, request):
        """Checks who opens a WebSocket, then hands it to the conversation's room."""
        environ = wsgi.build_environ(request, self.env, b"")
        prepare(environ)
        with app.request_context(environ):
            status, user_id, receiver_id = socket.authorize()
        if status != 101:
            return Response(
                "The conversation could not be opened.",
                status=status,
                headers=SECURITY_HEADERS | {"Cache-Control": "no-store"},
            )

        rooms = self.env.ROOMS
        room = rooms.get(rooms.idFromName(socket.room_key(user_id, receiver_id)))
        # Only these two headers reach the room, so a client cannot choose its own `X-Eco-User`.
        headers = {"Upgrade": "websocket", "X-Eco-User": user_id}
        return await room.fetch(Request(request.url, headers=headers))

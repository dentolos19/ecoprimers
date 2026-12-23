"""WebSockets for direct messages: who may open one, and how a room hears about changes."""

from flask import request

from lib import accounts, env, http
from lib.database import sql
from lib.log import log_error
from lib.models import User

PATH = "/ws/dm/"


def room_key(user_a: str, user_b: str) -> str:
    """Returns the key of the room two users share, whoever comes first."""
    return ":".join(sorted([user_a, user_b]))


def authorize() -> tuple[int, str, str]:
    """Returns 101 and both users' IDs when the current request may open its conversation, or an error status."""
    if request.headers.get("Upgrade", "").lower() != "websocket":
        return 426, "", ""
    # Browsers send cookies with WebSockets from any site and always name the site in `Origin`.
    if not http.is_own_origin(request.headers.get("Origin")):
        return 403, "", ""
    user = accounts.current_user()
    if user is None:
        return 401, "", ""
    receiver_id = request.path.removeprefix(PATH)
    if sql.session.get(User, receiver_id) is None:
        return 404, "", ""
    return 101, user.id, receiver_id


def notify(user_a: str, user_b: str, payload: dict) -> None:
    """Sends a payload to every WebSocket open in two users' room."""
    if "workers.env" not in request.environ:
        return

    from pyodide.ffi import run_sync

    rooms = env.binding("ROOMS")
    stub = rooms.get(rooms.idFromName(room_key(user_a, user_b)))

    try:
        run_sync(stub.broadcast(payload))
    except Exception as error:  # noqa: BLE001 - The message is already stored, and open pages also poll for it.
        log_error("room_broadcast_failed", error)

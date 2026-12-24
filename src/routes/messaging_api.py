from flask import request
from sqlalchemy import and_, or_

from lib import accounts, limits
from lib.accounts import require_login
from lib.database import commit, sql
from lib.models import Message, User
from lib.socket import notify
from main import app

MESSAGE_LIMIT = 2000


@app.route("/api/messages", methods=["GET"])
@require_login
def list_messages():
    user_id = accounts.require_user().id
    receiver_id = request.args.get("receiver_id")
    if request.args.get("sender_id") != user_id:
        return {"error": "Forbidden"}, 403
    if not receiver_id:
        return {"error": "receiver_id is required"}, 400
    try:
        limit = int(request.args.get("limit") or 50)
    except ValueError:
        return {"error": "limit must be an integer"}, 400
    if not 1 <= limit <= 100:
        return {"error": "limit must be between 1 and 100"}, 400

    messages = (
        sql.session.query(Message)
        .filter(
            or_(
                and_(Message.sender_id == user_id, Message.receiver_id == receiver_id),
                and_(Message.sender_id == receiver_id, Message.receiver_id == user_id),
            )
        )
        .order_by(Message.created_at.desc())
        .limit(limit)
        .all()
    )

    # A deleted message stays in the list without its text, so open conversations remove it.
    return [
        item if item["is_visible"] else item | {"message": ""}
        for item in (message.to_dict() for message in messages)
    ]


@app.route("/api/messages", methods=["POST"])
@require_login
def send_message():
    # The sender is always the signed-in user, never the request body.
    user_id = accounts.require_user().id

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Expected a JSON object"}, 400
    receiver_id = data.get("receiver_id")
    content = data.get("content")

    if not isinstance(receiver_id, str) or not receiver_id:
        return {"error": "receiver_id is required"}, 400
    if not isinstance(content, str) or not content.strip():
        return {"error": "Message content cannot be empty"}, 400
    if len(content) > MESSAGE_LIMIT:
        return {"error": f"Messages are limited to {MESSAGE_LIMIT} characters"}, 400
    if sql.session.get(User, receiver_id) is None:
        return {"error": "This member does not exist"}, 404
    if not limits.check_publish(user_id):
        return {"error": "Too many messages. Wait a minute and try again."}, 429

    message = Message(sender_id=user_id, receiver_id=receiver_id, message=content)
    sql.session.add(message)
    if not commit("message_failed"):
        return {"error": "The message could not be sent"}, 503

    result = message.to_dict()
    notify(user_id, receiver_id, {"type": "message", "data": result})
    return result, 201

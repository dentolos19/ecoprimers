from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload

from lib import accounts
from lib.database import commit, sql
from lib.models import Message, Rooms, User
from lib.socket import notify
from main import app
from utils import require_login, text_field


def ensure_room(user_id: str, receiver_id: str) -> None:
    """Records that two members have a conversation."""
    room = (
        sql.session.query(Rooms)
        .filter(
            or_(
                and_(Rooms.user_1 == user_id, Rooms.user_2 == receiver_id),
                and_(Rooms.user_1 == receiver_id, Rooms.user_2 == user_id),
            )
        )
        .first()
    )
    if not room:
        sql.session.add(Rooms(user_1=user_id, user_2=receiver_id))
        commit("room_creation_failed")


@app.route("/community/messages")
@app.route("/community/messages/<receiver_id>")
@require_login
def messaging(receiver_id=None):
    user_id = accounts.require_user().id
    receiver = None

    if receiver_id:
        receiver = sql.session.get(User, receiver_id)
        if receiver is None:
            abort(404, "This member does not exist or was removed.")
        ensure_room(user_id, receiver_id)

    return render_template(
        "messaging.html",
        users=sql.session.query(User.id, User.name)
        .filter(User.id != user_id)
        .order_by(User.name)
        .all(),
        sender_id=user_id,
        receiver=receiver,
    )


@app.route("/community/search-results")
@require_login
def search_messages():
    user_id = accounts.require_user().id
    search_query = request.args.get("search_query", "").strip()
    messages = []
    if search_query:
        messages = (
            sql.session.query(Message)
            .options(joinedload(Message.sender), joinedload(Message.receiver))
            .filter(Message.is_visible)
            .filter(Message.message.like(f"%{search_query}%"))
            .filter(or_(Message.receiver_id == user_id, Message.sender_id == user_id))
            .order_by(Message.created_at.desc())
            .limit(50)
            .all()
        )

    return render_template(
        "search-results.html", messages=messages, search_query=search_query
    )


def set_visibility(message: Message, visible: bool, event: str) -> bool:
    """Hides or restores a message and tells both members' open conversations."""
    message_id = message.id
    pair = (message.sender_id, message.receiver_id)
    message.is_visible = visible
    if not commit(event, message_id=message_id):
        return False
    kind = "message_restored" if visible else "message_deleted"
    notify(*pair, {"type": kind, "message_id": message_id})
    return True


@app.route("/community/messages/<receiver_id>/<message_id>", methods=["POST"])
@require_login
def delete_message(receiver_id, message_id):
    message = (
        sql.session.query(Message)
        .filter_by(
            id=message_id,
            receiver_id=receiver_id,
            sender_id=accounts.require_user().id,
        )
        .first()
    )
    if message is None:
        abort(404, "This message does not exist or was removed.")

    if not set_visibility(message, False, "message_deletion_failed"):
        flash("We could not delete the message. Please try again.", "danger")

    return redirect(url_for("messaging", receiver_id=receiver_id))


@app.route("/community/messages/deleted")
@require_login
def deleted_messages():
    messages = (
        sql.session.query(Message)
        .options(joinedload(Message.receiver))
        .filter_by(sender_id=accounts.require_user().id, is_visible=False)
        .order_by(Message.created_at.desc())
        .limit(100)
        .all()
    )
    return render_template("deleted-messages.html", messages=messages)


@app.route("/community/messages/deleted/restore", methods=["POST"])
@require_login
def restore_message():
    message = (
        sql.session.query(Message)
        .filter_by(
            id=text_field("message_restoration", 100),
            sender_id=accounts.require_user().id,
        )
        .first()
    )
    if message is None:
        abort(404, "This message does not exist or was removed.")

    if set_visibility(message, True, "message_restoration_failed"):
        flash("The message was restored.", "success")
    else:
        flash("We could not restore the message. Please try again.", "danger")
    return redirect(url_for("deleted_messages"))

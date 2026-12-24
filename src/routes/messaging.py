from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy import Row, case, desc, func, or_
from sqlalchemy.orm import joinedload

from lib import accounts
from lib.accounts import require_login
from lib.database import commit, contains, sql
from lib.forms import text_field
from lib.models import Message, User
from lib.socket import notify
from main import app


def latest_messages(user_id: str) -> dict[str, Row]:
    """Returns the newest visible message of each of a member's conversations, newest first, by the other member's ID."""
    other = case(
        (Message.sender_id == user_id, Message.receiver_id), else_=Message.sender_id
    ).label("other")
    # With a single `max`, SQLite takes the other columns from the row that holds it.
    rows = (
        sql.session.query(
            other,
            func.max(Message.created_at, type_=Message.created_at.type).label(
                "sent_at"
            ),
            Message.message,
            Message.sender_id,
        )
        .filter(Message.is_visible)
        .filter(or_(Message.receiver_id == user_id, Message.sender_id == user_id))
        .group_by("other")
        .order_by(desc("sent_at"))
        .all()
    )
    return {row.other: row for row in rows}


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

    members = (
        sql.session.query(User.id, User.name)
        .filter(User.id != user_id)
        .order_by(User.name)
        .all()
    )
    latest = latest_messages(user_id)
    names = {member.id: member.name for member in members}

    return render_template(
        "messaging.html",
        conversations=[
            (names[other], message)
            for other, message in latest.items()
            if other in names
        ],
        others=[member for member in members if member.id not in latest],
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
            .filter(contains(Message.message, search_query))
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

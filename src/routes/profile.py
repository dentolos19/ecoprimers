from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy.orm import joinedload

from lib import accounts
from lib.accounts import require_login
from lib.database import add_once, commit, sql
from lib.forms import birthday_field, text_field
from lib.http import redirect_back
from lib.models import Event, EventAttendee, Post, Transaction, User, UserFollow
from main import app
from routes.auth import EMAIL_TAKEN


def find_member(user_id: str) -> User:
    user = sql.session.get(User, user_id)
    if user is None:
        abort(404, "This member does not exist or was removed.")
    return user


def find_follow(user_id: str, follower_id: str) -> UserFollow | None:
    return (
        sql.session.query(UserFollow)
        .filter_by(user_id=user_id, follower_id=follower_id)
        .first()
    )


def toggle_follow_status(user_id: str) -> None:
    """Follows a member, or unfollows them if the signed-in user already does."""
    member = find_member(user_id)
    follower = accounts.require_user()
    if member.id == follower.id:
        flash("You cannot follow yourself.", "info")
        return

    follow = find_follow(member.id, follower.id)
    if follow:
        sql.session.delete(follow)
        message = f"You unfollowed {member.name}."
    else:
        add_once(sql.session, UserFollow, user_id=member.id, follower_id=follower.id)
        message = f"You are following {member.name}."

    if commit("follow_failed", user_id=user_id):
        flash(message, "success")
    else:
        flash("We could not update who you follow. Please try again.", "danger")


def render_profile(user: User):
    viewer = accounts.require_user()
    query = sql.session.query
    return render_template(
        "profile.html",
        user=user,
        attendings=query(EventAttendee)
        .options(joinedload(EventAttendee.event))
        .filter_by(user_id=user.id)
        .join(EventAttendee.event)
        .order_by(Event.date.desc())
        .all(),
        posts=query(Post)
        .filter_by(user_id=user.id)
        .order_by(Post.created_at.desc())
        .all(),
        followers=query(UserFollow).filter_by(user_id=user.id).count(),
        followings=query(UserFollow).filter_by(follower_id=user.id).count(),
        transactions=query(Transaction).filter_by(user_id=user.id).count(),
        # Only the owner sees their email address and birthday.
        editable=user.id == viewer.id,
        following=find_follow(user.id, viewer.id) is not None,
    )


@app.route("/profile")
@require_login
def profile():
    return render_profile(accounts.require_user())


@app.route("/profile/<id>", methods=["GET", "POST"])
@require_login
def profile_other(id):
    if request.method == "POST":
        toggle_follow_status(id)
        return redirect_back(url_for("profile_other", id=id))

    return render_profile(find_member(id))


@app.route("/profile/edit", methods=["GET", "POST"])
@require_login
def profile_edit():
    user = accounts.require_user()

    if request.method == "POST":
        address = text_field("email", 254)
        name = text_field("name", 100)
        owner = accounts.find_user(address)

        problem = None
        if not name:
            problem = "Enter your name."
        elif not accounts.is_email(address):
            problem = "Enter a valid email address."
        elif owner is not None and owner.id != user.id:
            problem = EMAIL_TAKEN
        if problem:
            flash(problem, "danger")
            return render_template("profile-edit.html", form=request.form), 400

        if address != user.email:
            user.email = address
            user.email_verified_at = None
        user.name = name
        user.bio = text_field("bio", 1000)
        user.birthday = birthday_field()

        if commit("profile_update_failed"):
            # A new address ends the account's other sessions, but not this one.
            accounts.sign_in(user)
            flash("Your profile was updated.", "success")
            return redirect(url_for("profile"))
        flash("We could not save your profile. Please try again.", "danger")
        return render_template("profile-edit.html", form=request.form), 500

    return render_template(
        "profile-edit.html",
        form={
            "email": user.email,
            "name": user.name,
            "bio": user.bio or "",
            "birthday": user.birthday or "",
        },
    )


@app.route("/profile/<id>/followers")
@require_login
def profile_followers(id):
    follows = (
        sql.session.query(UserFollow)
        .options(joinedload(UserFollow.follower))
        .filter_by(user_id=find_member(id).id)
        .all()
    )
    return render_template(
        "profile-follows.html",
        title="Followers",
        member_id=id,
        empty="Nobody follows this member yet.",
        members=[follow.follower for follow in follows],
    )


@app.route("/profile/<id>/followings")
@require_login
def profile_followings(id):
    follows = (
        sql.session.query(UserFollow)
        .options(joinedload(UserFollow.user))
        .filter_by(follower_id=find_member(id).id)
        .all()
    )
    return render_template(
        "profile-follows.html",
        title="Following",
        member_id=id,
        empty="This member does not follow anyone yet.",
        members=[follow.user for follow in follows],
    )

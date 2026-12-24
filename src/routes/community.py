from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy.orm import joinedload, selectinload

from lib import accounts, limits, storage
from lib.accounts import require_login
from lib.database import add_once, commit, sql
from lib.forms import text_field
from lib.http import redirect_back
from lib.models import (
    Message,
    Post,
    PostComment,
    PostLike,
    PostSaved,
    User,
    UserFollow,
)
from main import app
from routes.profile import toggle_follow_status

# D1 binds at most 100 parameters per statement, and the related rows load with one per post.
POSTS_PER_PAGE = 30
POST_LIMIT = 5000
COMMENT_LIMIT = 1000
UPDATE_FAILED = "We could not update this post. Please try again."
TOO_MANY = "You are posting very quickly. Wait a minute and try again."

POST_DETAILS = (
    joinedload(Post.user),
    selectinload(Post.likes),
    selectinload(Post.saves),
    selectinload(Post.messages).joinedload(PostComment.user),
)


def find_post(post_id: str) -> Post:
    post = sql.session.get(Post, post_id)
    if post is None:
        abort(404, "This post does not exist or was removed.")
    return post


def find_own_post(post_id: str) -> Post:
    user = accounts.require_user()
    post = sql.session.query(Post).filter_by(id=post_id, user_id=user.id).first()
    if post is None:
        abort(404, "This post does not exist or was removed.")
    return post


def may_publish() -> bool:
    """Returns whether the signed-in user may publish now, and says why not."""
    if limits.check_publish(accounts.require_user().id):
        return True
    flash(TOO_MANY, "danger")
    return False


def back_to_post(post_id: str):
    """Returns to the page a post was shown on, at that post."""
    return redirect_back(url_for("community"), f"post-{post_id}")


def followed_members() -> list[User]:
    user = accounts.current_user()
    if user is None:
        return []
    return (
        sql.session.query(User)
        .join(UserFollow, UserFollow.user_id == User.id)
        .filter(UserFollow.follower_id == user.id)
        .order_by(User.name)
        .distinct()
        .all()
    )


@app.route("/community")
@app.route("/community/explore")
@require_login
def community():
    page = min(max(request.args.get("page", 1, type=int), 1), 100_000)
    posts = (
        sql.session.query(Post)
        .options(*POST_DETAILS)
        .order_by(Post.created_at.desc(), Post.id)
        .offset((page - 1) * POSTS_PER_PAGE)
        .limit(POSTS_PER_PAGE + 1)
        .all()
    )

    return render_template(
        "community.html",
        posts=posts[:POSTS_PER_PAGE],
        followings=followed_members(),
        page=page,
        has_more=len(posts) > POSTS_PER_PAGE,
    )


@app.route("/community/saved")
@require_login
def community_saved():
    saves = (
        sql.session.query(PostSaved)
        .options(joinedload(PostSaved.post).joinedload(Post.user))
        .filter_by(user_id=accounts.require_user().id)
        .order_by(PostSaved.created_at.desc())
        .all()
    )
    return render_template("community-saved.html", posts=[save.post for save in saves])


@app.route("/community/<post_id>")
def community_posted(post_id):
    post = sql.session.query(Post).options(*POST_DETAILS).filter_by(id=post_id).first()
    if post is None:
        abort(404, "This post does not exist or was removed.")

    return render_template(
        "community-post.html", post=post, followings=followed_members()
    )


@app.route("/community/post", methods=["GET", "POST"])
@require_login
def community_post():
    if request.method == "GET":
        return render_template("community-new.html", content="")

    content = text_field("content", POST_LIMIT)
    image = request.files.get("image")
    if not content:
        flash("Write something before you post.", "danger")
        return render_template("community-new.html", content=content), 400
    if not may_publish():
        return render_template("community-new.html", content=content), 429

    try:
        image_url = storage.upload_image(image) if image else None
    except storage.InvalidImage:
        flash(storage.INVALID_IMAGE, "danger")
        return render_template("community-new.html", content=content), 400

    sql.session.add(
        Post(user_id=accounts.require_user().id, content=content, image_url=image_url)
    )
    if not commit("post_failed"):
        flash("We could not publish your post. Please try again.", "danger")
        return render_template("community-new.html", content=content), 500

    flash("Your post was published.", "success")
    return redirect(url_for("community"))


@app.route("/community/posts/<post_id>", methods=["GET", "POST"])
@require_login
def community_edit(post_id):
    post = find_own_post(post_id)
    if request.method == "GET":
        return render_template("community-edit.html", post=post, content=post.content)

    content = text_field("content", POST_LIMIT)
    image = request.files.get("image")
    if not content:
        flash("Write something before you save.", "danger")
        return redirect(url_for("community_edit", post_id=post_id))
    if not may_publish():
        return render_template("community-edit.html", post=post, content=content), 429

    try:
        image_url = storage.upload_image(image) if image else post.image_url
    except storage.InvalidImage:
        flash(storage.INVALID_IMAGE, "danger")
        return render_template("community-edit.html", post=post, content=content), 400

    post.content = content
    post.image_url = image_url
    if commit("post_update_failed", post_id=post_id):
        flash("Your post was updated.", "success")
    else:
        flash("We could not save your post. Please try again.", "danger")
    return redirect(url_for("community"))


@app.route("/community/posts/<post_id>/delete", methods=["POST"])
@require_login
def community_delete(post_id):
    sql.session.delete(find_own_post(post_id))
    if commit("post_deletion_failed", post_id=post_id):
        flash("Your post was deleted.", "success")
    else:
        flash("We could not delete your post. Please try again.", "danger")
    return redirect(url_for("community"))


@app.route("/community/posts/<user_id>/follow", methods=["POST"])
@require_login
def toggle_follow(user_id):
    toggle_follow_status(user_id)
    return back_to_post(text_field("post_id", 100))


def toggle_reaction(model: type[PostLike] | type[PostSaved], post_id: str):
    """Adds the signed-in user's like or save to a post, or removes it.

    The page's script asks for JSON and updates the button in place. Without it, the form reloads the page.
    """
    post_id = find_post(post_id).id
    user_id = accounts.require_user().id
    mine = sql.session.query(model).filter_by(post_id=post_id, user_id=user_id)
    reactions = mine.all()

    # An old double click may have left two rows, so all of them go.
    for reaction in reactions:
        sql.session.delete(reaction)
    if not reactions:
        add_once(sql.session, model, post_id=post_id, user_id=user_id)
    saved = commit("reaction_failed", post_id=post_id)

    if request.accept_mimetypes.best == "application/json":
        if not saved:
            return {"error": UPDATE_FAILED}, 503
        count = sql.session.query(model).filter_by(post_id=post_id).count()
        return {"active": not reactions, "count": count}
    if not saved:
        flash(UPDATE_FAILED, "danger")
    return back_to_post(post_id)


@app.route("/community/posts/<post_id>/like", methods=["POST"])
@require_login
def toggle_like(post_id):
    return toggle_reaction(PostLike, post_id)


@app.route("/community/posts/<post_id>/save", methods=["POST"])
@require_login
def toggle_save(post_id):
    return toggle_reaction(PostSaved, post_id)


@app.route("/community/posts/<post_id>/share", methods=["POST"])
@require_login
def share_post(post_id):
    post = find_post(post_id)
    recipient_id = text_field("recipientId", 100)

    if not recipient_id or sql.session.get(User, recipient_id) is None:
        flash("Choose someone to share this post with.", "danger")
        return back_to_post(post_id)

    if not may_publish():
        return back_to_post(post_id)

    post.shares = Post.shares + 1
    sql.session.add(
        Message(
            sender_id=accounts.require_user().id,
            receiver_id=recipient_id,
            # The message needs a link that works outside the app.
            message=f"Check out this post: {url_for('community_posted', post_id=post_id, _external=True)}",  # nosemgrep: python.flask.security.audit.flask-url-for-external-true.flask-url-for-external-true
        )
    )
    if commit("share_failed", post_id=post_id):
        flash("Your post was shared.", "success")
    else:
        flash("We could not share this post. Please try again.", "danger")

    return back_to_post(post_id)


@app.route("/community/posts/<post_id>/comment", methods=["POST"])
@require_login
def post_comment(post_id):
    post_id = find_post(post_id).id
    message = text_field("comment_text", COMMENT_LIMIT)
    if not message:
        flash("Write a comment before you post it.", "danger")
        return back_to_post(post_id)

    if not may_publish():
        return back_to_post(post_id)

    sql.session.add(
        PostComment(
            message=message, post_id=post_id, user_id=accounts.require_user().id
        )
    )
    if commit("comment_failed", post_id=post_id):
        flash("Your comment was posted.", "success")
    else:
        flash("We could not post your comment. Please try again.", "danger")

    return back_to_post(post_id)

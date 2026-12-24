"""Sessions, password reset links, account lookups, and who may open a route."""

import hashlib
import hmac
import re
import secrets
from datetime import datetime
from functools import wraps
from urllib.parse import urlsplit, urlunsplit

from flask import abort, current_app, flash, g, redirect, request, session, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from lib.database import sql
from lib.models import User, UserRole

RESET_LINK_SECONDS = 60 * 60
# Written instead of a hash for accounts that only sign in with Google. No password matches it.
UNUSABLE_PREFIX = "!"
EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
PASSWORD_RULE = "Use at least 8 characters with an uppercase letter, a lowercase letter, and a symbol."


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="pbkdf2:sha1")


def unusable_password() -> str:
    return UNUSABLE_PREFIX + secrets.token_urlsafe(32)


def has_password(user: User) -> bool:
    return bool(user.password) and not user.password.startswith(UNUSABLE_PREFIX)


def is_strong_password(password: str) -> bool:
    return (
        8 <= len(password) <= 200
        and any(character.islower() for character in password)
        and any(character.isupper() for character in password)
        and any(not (character.isalnum() or character == "_") for character in password)
    )


def is_email(value: str) -> bool:
    return len(value) <= 254 and EMAIL_PATTERN.fullmatch(value) is not None


def find_user(email: str) -> User | None:
    """Finds an account by email in any letter case, preferring an exact match."""
    return (
        sql.session.query(User)
        .filter(func.lower(User.email) == email.lower())
        .order_by((User.email == email).desc())
        .first()
    )


def verify_password(user: User | None, password: str) -> bool:
    """Checks a password, doing the same work for an unknown account as for a wrong password."""
    if user is None or not has_password(user):
        hash_password(password)
        return False
    return check_password_hash(user.password, password)


def _timestamp(value: datetime | None) -> str:
    return value.isoformat(timespec="milliseconds") if value else ""


def stamp(user: User) -> str:
    """Fingerprints the credentials a session or reset link was issued for.

    It changes with the password, the email address, and its verification, which ends other sessions and unused reset
    links. It also covers the password hash, so knowing `SECRET_KEY` alone is not enough to forge either.
    """
    message = "\0".join(
        (user.id, user.password, user.email, _timestamp(user.email_verified_at))
    )
    key = str(current_app.secret_key).encode()
    return hmac.new(key, message.encode(), hashlib.sha256).hexdigest()


def sign_in(user: User) -> None:
    """Starts a new session, dropping whatever the browser held before except its theme."""
    theme = session.get("dark_mode")
    session.clear()
    if theme is not None:
        session["dark_mode"] = theme
    session["user_id"] = user.id
    session["stamp"] = stamp(user)
    g.user = user


def sign_out() -> None:
    theme = session.get("dark_mode")
    session.clear()
    if theme is not None:
        session["dark_mode"] = theme
    g.user = None


def current_user() -> User | None:
    """Returns the signed-in user, loaded once per request, or `None` when the session is no longer valid."""
    if "user" not in g:
        g.user = None
        user_id = session.get("user_id")
        user = sql.session.get(User, user_id) if user_id else None
        # An account without any password value predates `unusable_password`, so its stamp would be guessable.
        if (
            user is not None
            and user.password
            and hmac.compare_digest(str(session.get("stamp", "")), stamp(user))
        ):
            g.user = user
        elif user_id:
            sign_out()
    return g.user


def require_user() -> User:
    """Returns the signed-in user of a route behind `require_login`."""
    user = current_user()
    if user is None:
        abort(401)
    return user


def is_admin() -> bool:
    user = current_user()
    return user is not None and user.role == UserRole.ADMIN


def _reset_links() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(str(current_app.secret_key), salt="password-reset")


def create_reset_token(user: User) -> str:
    return _reset_links().dumps([user.id, stamp(user)])


def read_reset_token(token: str) -> User | None:
    """Returns the user a reset link belongs to. Using the link changes the password, so it works once."""
    try:
        user_id, issued_for = _reset_links().loads(token, max_age=RESET_LINK_SECONDS)
    except (BadData, TypeError, ValueError):
        return None
    user = sql.session.get(User, user_id)
    if user is None or not hmac.compare_digest(str(issued_for), stamp(user)):
        return None
    return user


# A download would leave someone on the sign-in page, so signing in never returns to one.
DOWNLOADS = {"export_transactions"}


def ask_to_sign_in():
    """Sends a visitor to the sign-in page, and remembers the page they opened for `after_sign_in`."""
    # `request.url` is percent-encoded, and only its path and query are kept, so it always stays on this site.
    target = urlsplit(request.url)
    page = urlunsplit(("", "", target.path, target.query, ""))
    if (
        request.method == "GET"
        and request.endpoint not in DOWNLOADS
        and len(page) <= 500
    ):
        session["next"] = page
    flash("Sign in to continue.", "info")
    return redirect(url_for("login"))


def after_sign_in(user: User, fallback: str):
    """Signs a user in and opens the page they first asked for, or `fallback`."""
    # Signing in clears the session, so this is read first.
    page = session.get("next")
    sign_in(user)
    return redirect(page or fallback)


def require_login(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        if current_user() is None:
            if request.path.startswith("/api/"):
                return {"error": "Sign in to continue."}, 401
            return ask_to_sign_in()

        return func(*args, **kwargs)

    return decorator


def require_admin(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        if not is_admin():
            if request.path.startswith("/api/"):
                return {"error": "Only administrators can do this."}, 403
            if current_user() is None:
                return ask_to_sign_in()
            flash("Only administrators can view this page.", "danger")
            return redirect(url_for("home"))

        return func(*args, **kwargs)

    return decorator

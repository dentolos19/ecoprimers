import os
from datetime import date
from functools import wraps
from urllib.parse import urlsplit, urlunsplit

from flask import flash, redirect, request, session, url_for

from lib import accounts, clock


def redirect_back(fallback: str, anchor: str = ""):
    """Returns to the page a form was sent from, at the element with the ID `anchor` when one is given."""
    try:
        target = urlsplit(request.referrer or "")
    except ValueError:
        return redirect(fallback)
    if (
        target.scheme not in {"http", "https"}
        or target.netloc.lower() != request.host.lower()
        or target.path.startswith("//")
        or "\\" in target.path
    ):
        return redirect(fallback)
    return redirect(
        urlunsplit(
            ("", "", target.path or "/", target.query, anchor or target.fragment)
        )
    )


def is_web_url(url: object) -> bool:
    """Checks that a URL from outside the app is an absolute HTTP or HTTPS link, never a `javascript:` URI."""
    if not isinstance(url, str):
        return False
    try:
        target = urlsplit(url.strip())
    except ValueError:
        return False
    return target.scheme.lower() in {"http", "https"} and bool(target.netloc)


def load_environment():
    from dotenv import load_dotenv

    for file in (".env", "../.env"):
        env = os.path.join(os.getcwd(), file)
        if os.path.exists(env):
            load_dotenv(env)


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


def after_sign_in(user: accounts.User, fallback: str):
    """Signs a user in and opens the page they first asked for, or `fallback`."""
    # Signing in clears the session, so this is read first.
    page = session.get("next")
    accounts.sign_in(user)
    return redirect(page or fallback)


def require_login(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        if accounts.current_user() is None:
            if request.path.startswith("/api/"):
                return {"error": "Sign in to continue."}, 401
            return ask_to_sign_in()

        return func(*args, **kwargs)

    return decorator


def require_admin(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        if not accounts.is_admin():
            if request.path.startswith("/api/"):
                return {"error": "Only administrators can do this."}, 403
            if accounts.current_user() is None:
                return ask_to_sign_in()
            flash("Only administrators can view this page.", "danger")
            return redirect(url_for("home"))

        return func(*args, **kwargs)

    return decorator


def text_field(name: str, limit: int) -> str:
    """Returns a trimmed form field, cut to `limit` characters, or an empty string when it is missing."""
    return request.form.get(name, "").strip()[:limit]


def parse_date(value: str | None) -> date | None:
    """Reads a date from a form or link, or returns `None` when it is not one."""
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


def birthday_field() -> str:
    """Returns the form's optional birthday, or an empty string when it is not a past date."""
    birthday = parse_date(text_field("birthday", 10))
    return birthday.isoformat() if birthday and birthday <= clock.today() else ""

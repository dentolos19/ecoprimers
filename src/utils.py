import os
from functools import wraps
from urllib.parse import urlsplit, urlunsplit

from flask import flash, redirect, request, url_for

from lib import accounts


def redirect_back(fallback: str):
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
        urlunsplit(("", "", target.path or "/", target.query, target.fragment))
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


def require_login(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        if accounts.current_user() is None:
            if request.path.startswith("/api/"):
                return {"error": "Sign in to continue."}, 401
            flash("Sign in to view this page.", "danger")
            return redirect(url_for("login"))

        return func(*args, **kwargs)

    return decorator


def require_admin(func):
    @wraps(func)
    def decorator(*args, **kwargs):
        if not accounts.is_admin():
            if request.path.startswith("/api/"):
                return {"error": "Only administrators can do this."}, 403
            flash("Only administrators can view this page.", "danger")
            return redirect(url_for("home"))

        return func(*args, **kwargs)

    return decorator


def text_field(name: str, limit: int) -> str:
    """Returns a trimmed form field, cut to `limit` characters, or an empty string when it is missing."""
    return request.form.get(name, "").strip()[:limit]

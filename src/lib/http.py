"""Rules for every HTTP response: security headers, caching, cross-site requests, safe links, and error pages."""

from urllib.parse import urlsplit, urlunsplit

from flask import Flask, Response, abort, redirect, render_template, request
from flask.sessions import SecureCookieSessionInterface
from werkzeug.exceptions import HTTPException

from lib.log import log_error

# The same set as the owner's other apps. `public/_headers` repeats it for static files, which skip the Worker.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; "
        "script-src 'self' https://cdn.jsdelivr.net https://challenges.cloudflare.com"
    ),
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
}

# Room for one image of `storage.MAX_IMAGE_BYTES` and the form fields around it.
MAX_REQUEST_BYTES = 9 * 1024 * 1024

MESSAGES = {
    401: "Sign in to continue.",
    400: "Something in that request was missing or invalid. Go back, check it, and try again.",
    403: "This request did not come from Eco Primers. Reload the page and try again.",
    404: "This page does not exist or was removed.",
    405: "This page does not support that action.",
    413: "That upload is too large. Choose an image under 8 MB.",
    429: "Too many requests. Wait a minute and try again.",
}
FAILURE = "Something went wrong on our side. Please try again."


class SessionInterface(SecureCookieSessionInterface):
    """Marks the session cookie `Secure` everywhere except on a local HTTP server."""

    def get_cookie_secure(self, app: Flask) -> bool:
        return request.is_secure


def is_own_origin(source: str | None) -> bool:
    """Returns whether an `Origin` or `Referer` value names the site this request was sent to."""
    try:
        target = urlsplit(source or "")
    except ValueError:
        return False
    return f"{target.scheme}://{target.netloc}" == request.host_url.rstrip("/")


def is_same_origin() -> bool:
    site = request.headers.get("Sec-Fetch-Site")
    if site is not None:
        return site in {"same-origin", "none"}
    return is_own_origin(request.headers.get("Origin") or request.referrer)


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


def secure_response(response: Response) -> Response:
    """Adds the headers a route did not set itself."""
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    # Workers Cache stores a response without `Cache-Control` for two hours, even a signed-in page.
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def error_response(status: int, message: str):
    if request.path.startswith("/api/"):
        return {"error": message}, status
    try:
        page = render_template("error.html", status=status, message=message)
    except Exception as error:  # noqa: BLE001 - The page needs the database, which may be what failed.
        log_error("error_page_failed", error)
        page = Response(message, content_type="text/plain; charset=utf-8")
    return page, status


def init(app: Flask) -> None:
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES
    app.config["SESSION_COOKIE_NAME"] = "ecoprimers.session"
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.session_interface = SessionInterface()
    app.after_request(secure_response)

    @app.before_request
    def reject_cross_site_requests():
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not is_same_origin():
            abort(403)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        status = error.code or 500
        if status < 400:
            return error
        # A description passed to `abort` is written for users; Werkzeug's own is not.
        custom = error.description if status in {403, 404, 429, 503} else None
        if custom == type(error).description:
            custom = None
        body, status = error_response(status, custom or MESSAGES.get(status, FAILURE))
        response = app.make_response((body, status))
        if status == 405 and (allow := dict(error.get_headers()).get("Allow")):
            response.headers["Allow"] = allow
        return response

    @app.errorhandler(Exception)
    def handle_failure(error: Exception):
        log_error("request_failed", error, route=request.endpoint)
        return error_response(500, FAILURE)

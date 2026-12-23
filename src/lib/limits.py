"""Rate limits on sign-in, emails, AI requests, and what members publish, counted by Workers Rate Limit bindings."""

from flask import request

from lib import env
from lib.log import log_error


def client_address() -> str:
    return request.headers.get("CF-Connecting-IP") or request.remote_addr or "unknown"


def within_limit(binding: str, key: str) -> bool:
    """Returns whether `key` is within the binding's limit. A failing limiter never fails a request."""
    if request.environ.get("workers.env") is None:
        # Outside the Workers runtime, such as in tests, there is no binding to count with.
        return True

    from pyodide.ffi import run_sync

    try:
        # The Workers SDK converts the options to JavaScript and the outcome back to Python.
        outcome = run_sync(env.binding(binding).limit({"key": key}))
        success = outcome["success"] if isinstance(outcome, dict) else outcome.success
        return bool(success)
    except Exception as error:  # noqa: BLE001 - A failing limiter must not lock everyone out.
        log_error("rate_limit_failed", error, binding=binding)
        return True


def check(route: str, account: str) -> bool:
    """Returns whether the request is within the limits for its client address and the account it targets."""
    return within_limit(
        "AUTH_IP_LIMIT", f"{route}:ip:{client_address()}"
    ) and within_limit(
        "AUTH_ACCOUNT_LIMIT", f"{route}:account:{account.strip().lower()}"
    )


def check_ai(user_id: str) -> bool:
    """Returns whether a user may start another AI request, which costs money."""
    return within_limit("AI_LIMIT", f"user:{user_id}")


def check_email(address: str) -> bool:
    """Returns whether another email may go to an address, so nobody can flood someone's inbox."""
    return within_limit("EMAIL_LIMIT", f"address:{address.strip().lower()}")


def check_publish(user_id: str) -> bool:
    """Returns whether a user may publish another post, comment, or message."""
    return within_limit("PUBLISH_LIMIT", f"user:{user_id}")

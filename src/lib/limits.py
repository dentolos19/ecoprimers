"""Rate limits on sign-in and password resets, counted by Workers Rate Limit bindings."""

from flask import request

from lib import env


def client_address() -> str:
    return request.headers.get("CF-Connecting-IP") or request.remote_addr or "unknown"


def check(route: str, account: str) -> bool:
    """Return whether the request is within the limits for its client address and the account it targets."""
    workers_env = request.environ.get("workers.env")
    if workers_env is None:
        # Outside the Workers runtime, such as in tests, there is no binding to count with.
        return True

    from pyodide.ffi import run_sync

    keys = {
        "AUTH_IP_LIMIT": f"{route}:ip:{client_address()}",
        "AUTH_ACCOUNT_LIMIT": f"{route}:account:{account.strip().lower()}",
    }
    for binding, key in keys.items():
        try:
            # The Workers SDK converts the options to JavaScript and the outcome back to Python.
            outcome = run_sync(env.binding(binding).limit({"key": key}))
        except Exception as error:  # noqa: BLE001 - A failing limiter must not lock everyone out.
            print(f"Rate limit check failed: {error}")
            continue
        if not _succeeded(outcome):
            return False
    return True


def _succeeded(outcome) -> bool:
    success = outcome["success"] if isinstance(outcome, dict) else outcome.success
    return bool(success)

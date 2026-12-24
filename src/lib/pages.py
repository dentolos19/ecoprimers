"""What every page's template can use: the signed-in user, their theme, and the addresses of static files."""

import os
from typing import Any

from flask import Flask, session

from lib import accounts, clock


def static(path: str) -> str:
    """Returns the address of a file in `public`. All of them are in its `static` folder except the icon."""
    return f"/{path}" if path == "icon.png" else f"/static/{path}"


def page_values() -> dict[str, Any]:
    user = accounts.current_user()
    return {
        "static": static,
        "turnstile_site_key": os.environ.get("TURNSTILE_SITE_KEY", ""),
        "password_rule": accounts.PASSWORD_RULE,
        "current_date": clock.today().isoformat(),
        "is_logged_in": user is not None,
        "is_admin_user": accounts.is_admin(),
        "user_id": user.id if user else None,
        "user_name": user.name if user else "",
        "user_points": user.points if user else 0,
        # `None` until the user picks one, which leaves the choice to their system.
        "dark_mode": session.get("dark_mode"),
    }


def init(app: Flask) -> None:
    app.context_processor(page_values)

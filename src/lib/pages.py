"""What every page's template can use: the signed-in user, their theme, and the addresses of static files."""

import os
from typing import Any

from flask import Flask, request, session

from lib import accounts, clock, google

ICONS = {
    "apple-touch-icon.png",
    "favicon.ico",
    "icon-192.png",
    "icon-maskable.png",
    "icon.png",
    "icon.svg",
    "site.webmanifest",
}
SITE_URL = "https://ecoprimers.dennise.me"
# Pages that search engines may list, which anyone can open without an account. `public/sitemap.xml` lists them too.
PUBLIC_PAGES = {"/", "/news"}


def static(path: str) -> str:
    """Returns the address of a file in `public`. All of them are in its `static` folder except the icons."""
    return f"/{path}" if path in ICONS else f"/static/{path}"


def page_values() -> dict[str, Any]:
    user = accounts.current_user()
    return {
        "static": static,
        "site_url": SITE_URL,
        "is_public_page": request.path in PUBLIC_PAGES,
        "turnstile_site_key": os.environ.get("TURNSTILE_SITE_KEY", ""),
        "has_google": google.is_enabled(),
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

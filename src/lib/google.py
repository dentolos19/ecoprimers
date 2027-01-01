import os
from typing import Any

from flask import Flask

auth: Any = None


def is_enabled() -> bool:
    """Google sign-in is off without its keys, as in local development."""
    return bool(os.environ.get("GOOGLE_CLIENT_ID"))


def init(app: Flask):
    from authlib.integrations.flask_client import OAuth

    global auth

    if auth is not None:
        return

    # Authlib keeps the state and nonce in the session and checks both when Google redirects back.
    auth = OAuth(app).register(
        name="google",
        client_id=os.environ.get("GOOGLE_CLIENT_ID"),
        client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile", "default_timeout": 10},
    )

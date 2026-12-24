"""A signed-in browser and an in-memory database for tests that go through the whole app."""

import io
import sys
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest.mock import PropertyMock, patch

import requests
from PIL import Image
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session
from werkzeug.security import generate_password_hash

from lib import news, weather
from lib.database import Database
from lib.models import Base, User, UserRole
from main import app

PASSWORD = "Passw0rd!"
# One iteration keeps the tests fast.
PASSWORD_HASH = generate_password_hash(PASSWORD, method="pbkdf2:sha1:1")
SAME_ORIGIN = {"Sec-Fetch-Site": "same-origin"}


def image_bytes(image_format: str = "PNG", color: str = "black") -> bytes:
    data = io.BytesIO()
    Image.new("RGB", (1, 1), color).save(data, format=image_format)
    return data.getvalue()


def sqlite_engine() -> Engine:
    """Creates a SQLite engine that enforces foreign keys, as D1 does."""
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: Any, record: Any) -> None:
        connection.execute("PRAGMA foreign_keys = ON")

    return engine


class FakeLimiter:
    def __init__(self, allowed: bool = True):
        self.allowed = allowed
        self.keys: list[str] = []

    def limit(self, options):
        self.keys.append(options["key"])
        return {"success": self.allowed}


def limiters(**overrides) -> dict:
    names = (
        "AI_LIMIT",
        "AUTH_ACCOUNT_LIMIT",
        "AUTH_IP_LIMIT",
        "EMAIL_LIMIT",
        "PUBLISH_LIMIT",
    )
    return {name: FakeLimiter() for name in names} | overrides


class AppTestCase(unittest.TestCase):
    """Members `alice` and `bob` and the administrator `admin`, all with `PASSWORD`."""

    def setUp(self):
        ffi = ModuleType("pyodide.ffi")
        ffi.run_sync = lambda value: value  # ty: ignore[missing-attribute]
        self.start(
            patch.dict(
                sys.modules, {"pyodide": ModuleType("pyodide"), "pyodide.ffi": ffi}
            )
        )
        self.start(patch.dict(app.config, {"SECRET_KEY": "test-secret"}))
        # No test reaches the network.
        offline = requests.ConnectionError("offline")
        self.start(patch("requests.sessions.Session.request", side_effect=offline))
        self.send_email = self.start(patch("lib.email.send"))
        self.start(patch.multiple(news, _articles=[], _expires=0.0))
        self.start(patch.object(weather, "_reports", {}))

        engine = sqlite_engine()
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.start(
            patch.object(
                Database, "engine", new_callable=PropertyMock, return_value=engine
            )
        )
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.add(
            *(
                User(
                    id=name,
                    name=name.capitalize(),
                    email=f"{name}@example.test",
                    password=PASSWORD_HASH,
                    points=100,
                    role=UserRole.ADMIN if name == "admin" else UserRole.USER,
                )
                for name in ("alice", "bob", "admin")
            )
        )

    def start(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def add(self, *rows):
        self.db.add_all(rows)
        self.db.commit()

    def fetch(self, model, id):
        """Reads a row as the database holds it now."""
        self.db.rollback()
        self.db.expire_all()
        return self.db.get(model, id)

    def browser(self, user: str | None = None, **bindings):
        """Returns a client that sends what a browser on this site would, signed in as `user`."""
        client = app.test_client()
        client.environ_base["HTTP_SEC_FETCH_SITE"] = "same-origin"
        if user:
            response = client.post(
                "/login", data={"email": f"{user}@example.test", "password": PASSWORD}
            )
            self.assertEqual(response.status_code, 302)
        if bindings:
            client.environ_base["workers.env"] = SimpleNamespace(**bindings)  # ty: ignore[invalid-assignment]
        return client
